"""运行控制器：状态机 + subprocess 调用 Kimi Code CLI + 人工审批 + 脱敏检查 + 断点恢复。

调用形式（阶段0实测）：kimi -p "<提示词>" --agent=<名字> --output-format stream-json
仅使用本机已登录的 CLI，不调用任何额外付费 API。

状态机：gate1(人工确认) → calc(Python计算) → analyze → check → write → review
        ↺ 审核 REVISE 且轮次<3 → 回到 write（最多三轮）
        PASS → gate2(人工批准) → 脱敏扫描 → DELIVERED
        第3轮仍 REVISE → FAILED（暂停交付，不得伪造成合格）
        CLI失败/超时/产物缺失/完整性破坏 → PAUSED（如实记录，可修复后续跑）

纪律：
- 质量审核 PASS ≠ 发行条件通过，两者在 FINAL_STATUS 中分列；
- 发行条件的数值判定只由 Python（calc_results.json）作出；
- 运行期间锁定输入文件与知识库（只读+哈希校验），Agent 不得修改。
"""

import hashlib
import json
import os
import stat
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from src import evidence_check as ec
from src import finance_calc as fc
from src import sensitive_scan
from src import validator as v

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_REVIEW_ROUNDS = 3
AGENT_TIMEOUT_SEC = 1800
RETRY_LIMIT = 1

AGENTS = {
    "analyze": "bond-financial-analyst",
    "check": "bond-regulatory-researcher",
    "write": "bond-report-writer",
    "review": "bond-independent-reviewer",
}

ARTIFACTS = {
    "analyze": "analysis/01_financial_analysis.md",
    "check_md": "checks/02_regulatory_checklist.md",
    "check_json": "checks/02_checks.json",
    "write": "report/03_draft_report.md",
}


class StepFailed(Exception):
    pass


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def real_cli_invoker(agent_name, prompt, run_dir, timeout=AGENT_TIMEOUT_SEC):
    """真实调用 Kimi Code CLI；返回结果字典。stdout/stderr 留痕到 logs_raw/。"""
    logs = Path(run_dir) / "logs_raw"
    logs.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%H%M%S")
    cmd = ["kimi", "-p", prompt, f"--agent={agent_name}", "--output-format", "stream-json"]
    started = time.time()
    try:
        proc = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=timeout)
        duration = time.time() - started
        (logs / f"{agent_name}-{stamp}.stdout.jsonl").write_text(proc.stdout, encoding="utf-8")
        (logs / f"{agent_name}-{stamp}.stderr.log").write_text(proc.stderr, encoding="utf-8")
        session_id = None
        for line in proc.stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "session.resume_hint":
                session_id = event.get("session_id")
        return {"ok": proc.returncode == 0, "exit_code": proc.returncode,
                "session_id": session_id, "duration_sec": round(duration, 1), "error": None}
    except subprocess.TimeoutExpired:
        return {"ok": False, "exit_code": None, "session_id": None,
                "duration_sec": timeout, "error": f"超时（>{timeout}秒）"}
    except OSError as e:
        return {"ok": False, "exit_code": None, "session_id": None, "duration_sec": 0, "error": str(e)}


class RunController:
    def __init__(self, run_dir, invoker=None, prompter=None):
        self.run_dir = Path(run_dir)
        self.state = json.loads((self.run_dir / "state.json").read_text(encoding="utf-8"))
        self.invoker = invoker or real_cli_invoker
        self.prompter = prompter or (lambda msg: input(msg + " [y/n] ").strip().lower() in ("y", "yes", "是"))

    # ---------- 构造与恢复 ----------
    @classmethod
    def new_run(cls, company_path, bond_path, outputs_root=PROJECT_ROOT / "outputs", kb_path=None, **kwargs):
        run_id = "run-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = Path(outputs_root) / run_id
        n = 2
        while run_dir.exists():
            run_dir = Path(outputs_root) / f"{run_id}-{n}"
            n += 1
        for sub in ("calc", "analysis", "checks", "report", "review", "evidence", "logs_raw"):
            (run_dir / sub).mkdir(parents=True, exist_ok=True)
        kb = Path(kb_path) if kb_path else PROJECT_ROOT / "knowledge" / "regulations.json"
        state = {
            "run_id": run_dir.name,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "status": "IN_PROGRESS",
            "company_path": str(company_path),
            "bond_path": str(bond_path),
            "input_hashes": {},
            "artifact_hashes": {},
            "kb": None,
            "steps": {},
            "round": 1,
            "reviews": {},
            "issuance_screen": None,
            "history": [],
        }
        ctrl = cls.__new__(cls)
        ctrl.run_dir = run_dir
        ctrl.state = state
        ctrl.invoker = kwargs.get("invoker") or real_cli_invoker
        ctrl.prompter = kwargs.get("prompter") or (lambda msg: input(msg + " [y/n] ").strip().lower() in ("y", "yes", "是"))
        ctrl._snapshot_inputs(kb)
        ctrl._save()
        ctrl.log("run_created", company=str(company_path), bond=str(bond_path))
        return ctrl

    def _snapshot_inputs(self, kb):
        for key, path in (("company", self.state["company_path"]), ("bond", self.state["bond_path"])):
            self.state["input_hashes"][key] = sha256_file(path)
        if kb.exists():
            self.state["kb"] = {"path": str(kb), "sha256": sha256_file(kb)}
            try:
                self.state["kb"]["version"] = json.loads(kb.read_text(encoding="utf-8")).get("version")
            except (json.JSONDecodeError, OSError):
                self.state["kb"]["version"] = None

    # ---------- 状态与日志 ----------
    def _save(self):
        self.state["updated_at"] = now_iso()
        (self.run_dir / "state.json").write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def log(self, event, **detail):
        record = {"ts": now_iso(), "event": event, **detail}
        with open(self.run_dir / "run_log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _mark_done(self, step, **extra):
        self.state["steps"][step] = "done"
        self.state["history"].append({"step": step, "at": now_iso(), **extra})
        self._save()

    def _step_done(self, step):
        return self.state["steps"].get(step) == "done"

    def gate(self, message):
        approved = bool(self.prompter(message))
        self.log("gate", message=message[:60], approved=approved)
        return approved

    # ---------- 完整性 ----------
    def verify_integrity(self):
        """校验原始输入、知识库、计算产物哈希；返回问题列表（空=通过）。"""
        problems = []
        for key, path in (("company", self.state["company_path"]), ("bond", self.state["bond_path"])):
            if not Path(path).exists():
                problems.append(f"输入文件丢失：{path}")
            elif sha256_file(path) != self.state["input_hashes"][key]:
                problems.append(f"输入文件被修改：{path}（运行期间必须只读）")
        kb = self.state.get("kb")
        if kb and Path(kb["path"]).exists():
            if sha256_file(kb["path"]) != kb["sha256"]:
                problems.append(f"监管知识库被修改：{kb['path']}（运行期间只读）")
        calc_json = self.run_dir / "calc" / "calc_results.json"
        if calc_json.exists() and self._step_done("calc") and self.state.get("calc_sha256"):
            if sha256_file(calc_json) != self.state["calc_sha256"]:
                problems.append("calc_results.json 被修改（计算产物必须不可篡改）")
        for path_str, expected in self.state.get("artifact_hashes", {}).items():
            p = Path(path_str)
            if not p.exists():
                problems.append(f"产物丢失：{path_str}")
            elif sha256_file(p) != expected:
                problems.append(f"产物被修改：{path_str}（已完成的 Agent 产物必须不可篡改）")
        return problems

    def _lock_inputs(self):
        targets = [Path(self.state["company_path"]), Path(self.state["bond_path"]),
                   self.run_dir / "calc"]
        if self.state.get("kb"):
            targets.append(Path(self.state["kb"]["path"]))
        targets += [Path(p) for p in self.state.get("artifact_hashes", {})]
        for t in targets:
            if t.is_file():
                os.chmod(t, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            elif t.is_dir():
                for p in t.rglob("*"):
                    if p.is_file():
                        os.chmod(p, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

    def _unlock_inputs(self):
        targets = [Path(self.state["company_path"]), Path(self.state["bond_path"]),
                   self.run_dir / "calc"]
        if self.state.get("kb"):
            targets.append(Path(self.state["kb"]["path"]))
        targets += [Path(p) for p in self.state.get("artifact_hashes", {})]
        for t in targets:
            if t.is_file():
                os.chmod(t, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
            elif t.is_dir():
                for p in t.rglob("*"):
                    if p.is_file():
                        os.chmod(p, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)

    # ---------- 步骤 ----------
    def step_calc(self):
        company, errs = v.load_json_file(self.state["company_path"])
        errors = errs + v.validate_company(company)
        bond, berrs = v.load_json_file(self.state["bond_path"])
        errors += berrs + v.validate_bond(bond)
        if errors:
            raise StepFailed("输入校验未通过：\n" + v.format_errors(errors))
        result = fc.compute_all(company, bond)
        fc.write_results_json(result, self.run_dir / "calc" / "calc_results.json")
        fc.write_working_paper_csv(result, self.run_dir / "calc" / "working_paper.csv")
        cov = result["coverage"]
        self.state["issuance_screen"] = {
            "coverage_multiple": cov["coverage_multiple"],
            "meets_coverage_threshold": cov["meets_threshold"],
            "source": "calc_results.json（Python 计算）",
        }
        self.state["calc_sha256"] = sha256_file(self.run_dir / "calc" / "calc_results.json")
        self._mark_done("calc", screen=self.state["issuance_screen"])
        self.log("calc_done", coverage=cov["coverage_multiple"], meets=cov["meets_threshold"])
        (self.run_dir / "evidence" / "calc.json").write_text(json.dumps({
            "step": "calc", "tool": "finance_calc.py", "ok": True, "at": now_iso(),
            "coverage_multiple": cov["coverage_multiple"],
            "meets_threshold": cov["meets_threshold"],
            "calc_json_sha256": self.state["calc_sha256"],
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def _build_prompt(self, step):
        """从 prompts/ 模板加载任务提示词，替换占位变量；返工轮次附加修订指令。"""
        templates = {"analyze": "step1_analyze.md", "check": "step2_check.md",
                     "write": "step3_write.md", "review": "step4_review.md"}
        text = (PROJECT_ROOT / "prompts" / templates[step]).read_text(encoding="utf-8").strip()
        prompt = text.format(
            company_path=self.state["company_path"],
            run_dir=self.run_dir,
            round=self.state["round"],
            sections_analyze="、".join(ec.REQUIRED_SECTIONS["analyze"]),
            sections_write="、".join(ec.REQUIRED_SECTIONS["write"]),
        )
        if step == "write" and self.state["round"] > 1:
            prompt += f" 这是第 {self.state['round']} 轮修订，请逐条处理 {self.run_dir}/review/04_review_round{self.state['round']-1}.md 中的问题。"
        return prompt

    def step_agent(self, step):
        artifact_map = {"analyze": [ARTIFACTS["analyze"]],
                        "check": [ARTIFACTS["check_md"], ARTIFACTS["check_json"]],
                        "write": [ARTIFACTS["write"]],
                        "review": [f"review/04_review_round{self.state['round']}.md"]}
        # 本步即将（重新）生成自己的产物：先移除本步产物的旧哈希登记，
        # 使下面的完整性校验只针对输入/知识库/计算产物/其他步骤的产物——
        # 返工重写（write 第2、3轮）覆盖自己产物属正常，覆盖成功后再重新登记哈希；
        # 而其他步骤已完成的产物（如 write 后的报告对 review 而言）仍被严格校验。
        for p in artifact_map[step] + [f"evidence/{step}.json"]:
            self.state.get("artifact_hashes", {}).pop(str(self.run_dir / p), None)
        problems = self.verify_integrity()
        if problems:
            raise StepFailed("完整性校验失败：\n" + "\n".join(problems))
        prompt = self._build_prompt(step)
        last = None
        for attempt in range(RETRY_LIMIT + 1):
            self.log("agent_invoked", step=step, agent=AGENTS[step], attempt=attempt + 1)
            self._lock_inputs()
            try:
                result = self.invoker(AGENTS[step], prompt, self.run_dir)
            finally:
                self._unlock_inputs()
            if result["ok"]:
                missing = [p for p in artifact_map[step] if not (self.run_dir / p).exists()]
                if not missing:
                    last = result
                    break
                result = {**result, "ok": False, "error": f"产物缺失：{missing}"}
            last = result
            self.log("agent_failed", step=step, attempt=attempt + 1,
                     exit_code=result.get("exit_code"), error=result.get("error"))
        if not last["ok"]:
            (self.run_dir / "evidence" / f"{step}.json").write_text(json.dumps({
                "step": step, "agent": AGENTS[step], "ok": False, "error": last.get("error"),
                "exit_code": last.get("exit_code"), "at": now_iso(),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            raise StepFailed(
                f"步骤 {step} 调用失败（重试 {RETRY_LIMIT} 次后仍失败）：exit={last.get('exit_code')} "
                f"error={last.get('error')}。手动回退：在项目根目录执行 "
                f"kimi -p \"<{step} 任务>\" --agent={AGENTS[step]}，完成后重新运行 runner 续跑。")

        structure_errors = self._check_structure(step)
        problems = self.verify_integrity()
        failed = bool(structure_errors or problems)
        (self.run_dir / "evidence" / f"{step}.json").write_text(json.dumps({
            "step": step, "agent": AGENTS[step], "ok": not failed, **{k: last.get(k) for k in
            ("exit_code", "session_id", "duration_sec")}, "at": now_iso(),
            "artifacts": artifact_map[step], "structure_errors": structure_errors + problems or None,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        if failed:
            raise StepFailed(
                f"步骤 {step} 产物校验失败：\n" + "\n".join(structure_errors + problems) +
                "\n（原始调用已成功，请检查产物后重跑本步骤）")
        # 产物结构校验通过后立即登记哈希：后续步骤运行期间这些产物只读且可校验，
        # 防止任何后续 Agent（尤其审核员）用 Write 覆盖已完成的产物（禁用 Edit ≠ 禁 Write）。
        hashes = self.state.setdefault("artifact_hashes", {})
        for p in artifact_map[step]:
            fp = self.run_dir / p
            hashes[str(fp)] = sha256_file(fp)
        ev_fp = self.run_dir / "evidence" / f"{step}.json"
        hashes[str(ev_fp)] = sha256_file(ev_fp)
        self._mark_done(step, round=self.state["round"] if step == "review" else None)
        self.log("step_done", step=step, round=self.state["round"])

    def _check_structure(self, step):
        errors = []
        if step in ("analyze", "write"):
            errors += ec.check_md_sections(self.run_dir / ARTIFACTS[step], ec.REQUIRED_SECTIONS[step])
        if step == "check":
            errors += ec.check_md_sections(self.run_dir / ARTIFACTS["check_md"], ec.REQUIRED_SECTIONS["check"])
            items, json_errors = ec.check_checks_json(self.run_dir / ARTIFACTS["check_json"])
            errors += json_errors
            if items:
                self.log("check_items", **ec.count_check_results(items))
        if step == "write":
            calc = json.loads((self.run_dir / "calc" / "calc_results.json").read_text(encoding="utf-8"))
            errors += ec.report_cites_calc(self.run_dir / ARTIFACTS["write"], calc)
        if step == "review":
            text = (self.run_dir / f"review/04_review_round{self.state['round']}.md").read_text(encoding="utf-8")
            verdict, issues = ec.parse_review_verdict(text)
            if verdict is None:
                errors += issues
            else:
                self.state["reviews"][str(self.state["round"])] = verdict
                self.log("review_verdict", round=self.state["round"], verdict=verdict)
        return errors

    def _gate_check_summary(self):
        """汇总 checks/02_checks.json 中法定门槛类（法定发行条件+禁止情形）判定。

        返回 {"fail": n, "unknown": n, "total": n}；知识库或清单缺失/损坏返回 None。
        仅识别知识库中存在的条目 id（mock 产物中的虚构 id 不计入）。
        """
        kb_path = (self.state.get("kb") or {}).get("path")
        checks_file = self.run_dir / "checks" / "02_checks.json"
        if not kb_path or not checks_file.exists():
            return None
        try:
            kb = json.loads(Path(kb_path).read_text(encoding="utf-8"))
            cats = {it["id"]: it["category"] for it in kb.get("items", [])}
            items = json.loads(checks_file.read_text(encoding="utf-8")).get("items", [])
        except (json.JSONDecodeError, OSError):
            return None
        gate = [it for it in items if cats.get(it.get("id")) in ("法定发行条件", "禁止情形")]
        return {"fail": sum(1 for it in gate if it.get("result") == "fail"),
                "unknown": sum(1 for it in gate if it.get("result") == "unknown"),
                "total": len(gate)}

    # ---------- 终态 ----------
    def _write_final_status(self, headline):
        screen = self.state.get("issuance_screen") or {}
        reviews = self.state.get("reviews", {})
        lines = [
            f"# 运行终态：{self.state['run_id']}",
            "",
            f"- 状态：{headline}",
            f"- 质量审核结论（独立审核员，报告质量）：{reviews or '未完成'}",
            "- 发行条件初筛（Python 强制计算，与质量审核相互独立，不得混淆）：",
            f"  - 可分配利润覆盖倍数：{fc.fmt(screen.get('coverage_multiple'))} 倍（门槛≥1.0）→ "
            f"{'满足' if screen.get('meets_coverage_threshold') else '不满足'}（仅该数值条件；完整条件以核查清单为准）",
        ]
        chk = self._gate_check_summary()
        if chk is not None:
            if chk["fail"]:
                gate_line = f"未通过初筛（法定门槛 fail {chk['fail']} 项 / unknown {chk['unknown']} 项）"
            elif chk["unknown"]:
                gate_line = (f"待核实（法定门槛 unknown {chk['unknown']} 项——关键发行条件未核实，"
                             f"不得表述为满足发行条件）")
            else:
                gate_line = "通过（以知识库当前版本覆盖范围为限）"
            lines.append("- 综合发行条件判断（监管核查清单法定门槛类，与上述数值初筛、质量审核三者分列）：")
            lines.append(f"  - {gate_line}")
        lines += [
            f"- 审核轮次上限：{MAX_REVIEW_ROUNDS}；本运行轮次记录：{self.state.get('round')}",
            f"- 生成时间：{now_iso()}",
        ]
        if self.state["status"] == "FAILED":
            lines += ["", "> ⚠️ 本运行未通过质量审核，不得作为合格报告交付。"]
        (self.run_dir / "FINAL_STATUS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _fail(self, reason):
        self.state["status"] = "FAILED"
        self._save()
        self.log("failed", reason=reason)
        self._write_final_status(f"FAILED（{reason}）")

    def _pause(self, reason):
        self.state["status"] = "PAUSED"
        self.state["pause_reason"] = reason
        self._save()
        self.log("paused", reason=reason)
        self._write_final_status(f"PAUSED（{reason}）")

    # ---------- 主流程 ----------
    def run(self):
        self.log("run_resumed", status=self.state["status"])
        if self.state["status"] in ("DELIVERED", "FAILED"):
            print(f"运行已是终态：{self.state['status']}（{self.run_dir}）")
            return self.state["status"]
        if self.state["status"] == "PAUSED":
            # 断点恢复：清除暂停标记后继续未完成步骤
            self.state["status"] = "IN_PROGRESS"
            self.state.pop("pause_reason", None)
            self._save()
        try:
            if not self._step_done("gate1"):
                if not self.gate(f"运行 {self.state['run_id']}：确认开始？（输入数据将锁定为只读）"):
                    self._pause("人工拒绝开始")
                    return "PAUSED"
                self._mark_done("gate1")

            for step in ("calc", "analyze", "check"):
                if not self._step_done(step):
                    (self.step_calc if step == "calc" else lambda s=step: self.step_agent(s))()
                if self.state["status"] == "PAUSED":
                    return "PAUSED"

            while True:
                for step in ("write", "review"):
                    if not self._step_done(f"{step}_r{self.state['round']}"):
                        self.step_agent(step)
                    self._mark_done(f"{step}_r{self.state['round']}")
                verdict = self.state["reviews"].get(str(self.state["round"]))
                if verdict == "PASS":
                    break
                if self.state["round"] >= MAX_REVIEW_ROUNDS:
                    self._fail(f"第 {MAX_REVIEW_ROUNDS} 轮审核仍不通过（VERDICT: REVISE）")
                    return "FAILED"
                self.state["round"] += 1
                self._save()
                self.log("rework", next_round=self.state["round"])

            company = json.loads(Path(self.state["company_path"]).read_text(encoding="utf-8"))
            bond = json.loads(Path(self.state["bond_path"]).read_text(encoding="utf-8"))
            tamper = ec.recompute_coverage(self.run_dir / "calc" / "calc_results.json", company, bond)
            if tamper:
                self._fail("计算产物与原始输入不一致：" + "；".join(tamper))
                return "FAILED"

            screen = self.state["issuance_screen"]
            if not self.gate(
                    f"质量审核 PASS。发行条件初筛（Python）：覆盖倍数 {fc.fmt(screen['coverage_multiple'])} 倍 → "
                    f"{'满足' if screen['meets_coverage_threshold'] else '不满足'}门槛（与质量结论独立）。批准交付？"
                    "（即使条件不满足，正确揭示风险的报告也可交付）"):
                self._pause("人工驳回交付")
                return "PAUSED"

            scan_targets = [self.run_dir / d for d in ("evidence", "calc", "analysis", "checks", "report", "review")]
            findings = []
            for t in scan_targets:
                findings += sensitive_scan.scan_path(t)
            if findings:
                self.log("scan_findings", count=len(findings), kinds=[f["kind"] for f in findings])
                self._pause(f"脱敏扫描发现 {len(findings)} 处疑似敏感信息，禁止交付（原始日志仅存本地 logs_raw/，不入库）")
                return "PAUSED"

            self.state["status"] = "DELIVERED"
            self._save()
            self.log("delivered")
            self._write_final_status("DELIVERED（质量审核通过 + 人工批准 + 脱敏扫描通过）")
            return "DELIVERED"
        except StepFailed as e:
            self._pause(str(e))
            return "PAUSED"


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    outputs = PROJECT_ROOT / "outputs"
    if argv and argv[0] == "resume":
        candidates = sorted(p for p in outputs.iterdir() if (p / "state.json").exists()
                            and json.loads((p / "state.json").read_text(encoding="utf-8"))["status"]
                            in ("IN_PROGRESS", "PAUSED"))
        if not candidates:
            print("没有可继续的运行。")
            return 0
        print("可继续的运行：")
        for i, p in enumerate(candidates):
            st = json.loads((p / "state.json").read_text(encoding="utf-8"))
            print(f"  {i}: {p.name}  status={st['status']} reason={st.get('pause_reason', '-')}")
        pick = candidates[int(input("编号：").strip())]
        print(RunController(pick).run())
        return 0
    companies = sorted((PROJECT_ROOT / "data" / "companies").glob("*.json"))
    bonds = sorted((PROJECT_ROOT / "data" / "bonds").glob("*.json"))
    print("企业文件：")
    for i, p in enumerate(companies):
        print(f"  {i}: {p.name}")
    print("债券文件：")
    for i, p in enumerate(bonds):
        print(f"  {i}: {p.name}")
    c = companies[int(input("企业编号：").strip())]
    b = bonds[int(input("债券编号：").strip())]
    ctrl = RunController.new_run(c, b)
    print(RunController(ctrl.run_dir).run())


if __name__ == "__main__":
    sys.exit(main())
