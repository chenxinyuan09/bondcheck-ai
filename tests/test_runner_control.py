"""运行控制器单元测试。

重要声明：本文件全部使用【模拟调用器 mock invoker】（本地假产物，标注"模拟 mock"），
仅验证状态机/审批/返工/恢复/质控逻辑，不是真实端到端 AI 运行。
真实 CLI 调用（real_cli_invoker）需待阶段6四 Agent 定义完成后才能端到端测试。
"""

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from src import runner
from src.runner import RunController


class MockInvoker:
    """模拟调用器：按步骤生成标注为模拟的产物；可编排故障/篡改/产物缺失。"""

    def __init__(self, verdicts=None, fail_on=None, skip_artifacts=None, tamper=None):
        self.verdicts = verdicts or {}
        self.fail_on = fail_on or set()
        self.skip = skip_artifacts or set()
        self.tamper = tamper  # callable(run_dir) -> None，模拟恶意行为
        self.calls = []

    def __call__(self, agent_name, prompt, run_dir):
        run_dir = Path(run_dir)
        self.calls.append(agent_name)
        step = next(k for k, agent in runner.AGENTS.items() if agent == agent_name)
        if step in self.fail_on:
            return {"ok": False, "exit_code": 1, "session_id": None,
                    "duration_sec": 0.1, "error": "模拟CLI故障（非真实调用）"}
        if step in self.skip:
            return {"ok": True, "exit_code": 0, "session_id": "mock-session-000",
                    "duration_sec": 0.1, "error": None}
        if self.tamper:
            self.tamper(run_dir)
        if step == "analyze":
            (run_dir / runner.ARTIFACTS["analyze"]).write_text(
                "# 财务分析【模拟 mock，非真实 Agent 输出】\n\n## 财务状况分析\n模拟内容\n\n## 风险识别\n模拟内容\n",
                encoding="utf-8")
        elif step == "check":
            (run_dir / runner.ARTIFACTS["check_md"]).write_text(
                "# 监管核查清单【模拟 mock】\n\n## 核查结论\n模拟结论\n", encoding="utf-8")
            (run_dir / runner.ARTIFACTS["check_json"]).write_text(json.dumps(
                {"items": [{"id": "R1", "item": "模拟核查项", "result": "pass", "basis": "模拟依据"}]},
                ensure_ascii=False), encoding="utf-8")
        elif step == "write":
            calc = json.loads((run_dir / "calc" / "calc_results.json").read_text(encoding="utf-8"))
            cov = calc["coverage"]
            (run_dir / runner.ARTIFACTS["write"]).write_text(
                "# 发债可行性初步筛查意见【模拟 mock，非真实 Agent 输出】\n\n"
                "## 发行条件核查\n"
                f"债券一年利息 {runner.fc.fmt(cov['annual_interest_wan'])} 万元，"
                f"最近三年平均可分配利润 {runner.fc.fmt(cov['avg_distributable_profit_wan'])} 万元，"
                f"可分配利润覆盖倍数 {runner.fc.fmt(cov['coverage_multiple'])} 倍。\n\n"
                "## 风险提示\n模拟风险\n", encoding="utf-8")
        elif step == "review":
            m = re.search(r"review/04_review_round(\d+)\.md", prompt)
            rnd = int(m.group(1))
            verdict = self.verdicts.get(rnd, "PASS")
            body = f"VERDICT: {verdict}\n"
            if verdict == "REVISE":
                body += "问题1：模拟审核问题（mock）\n问题2：第二个模拟问题（mock）\n"
            (run_dir / f"review/04_review_round{rnd}.md").write_text(body, encoding="utf-8")
        return {"ok": True, "exit_code": 0, "session_id": "mock-session-000",
                "duration_sec": 0.1, "error": None}


def make_controller(tmp, invoker, prompter=None, company="huaming_steel.json",
                    bond="huaming_bond.json", kb=None):
    tmp = Path(tmp)
    src_c = runner.PROJECT_ROOT / "data" / "companies" / company
    src_b = runner.PROJECT_ROOT / "data" / "bonds" / bond
    tc, tb = tmp / company, tmp / bond
    shutil.copy(src_c, tc)
    shutil.copy(src_b, tb)
    kwargs = {"invoker": invoker, "prompter": prompter or (lambda m: True)}
    if kb:
        kwargs["kb_path"] = kb
    return RunController.new_run(tc, tb, outputs_root=tmp / "outputs", **kwargs)


def read_log(run_dir):
    return [json.loads(l) for l in (Path(run_dir) / "run_log.jsonl").read_text(encoding="utf-8").splitlines()]


def read_state(run_dir):
    return json.loads((Path(run_dir) / "state.json").read_text(encoding="utf-8"))


class TestHappyPathMock(unittest.TestCase):
    def test_delivered_with_all_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker())
            status = ctrl.run()
            self.assertEqual(status, "DELIVERED")
            state = read_state(ctrl.run_dir)
            self.assertEqual(state["reviews"], {"1": "PASS"})
            # 质量审核 PASS 与发行条件初筛在终态文件中分列（不得混淆）
            final = (Path(ctrl.run_dir) / "FINAL_STATUS.md").read_text(encoding="utf-8")
            self.assertIn("质量审核结论", final)
            self.assertIn("发行条件初筛", final)
            self.assertIn("7.67", final)
            # 每步均有脱敏证据（session_id 已记录），无原始 CLI 日志目录内容
            for step in ("calc", "analyze", "check", "write", "review"):
                ev = json.loads((Path(ctrl.run_dir) / "evidence" / f"{step}.json").read_text(encoding="utf-8"))
                self.assertTrue(ev["ok"], step)
            self.assertIn("delivered", [e["event"] for e in read_log(ctrl.run_dir)])

    def test_terminal_run_not_reinvoked(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker())
            self.assertEqual(ctrl.run(), "DELIVERED")
            spy = MockInvoker()
            status = RunController(ctrl.run_dir, invoker=spy, prompter=lambda m: True).run()
            self.assertEqual(status, "DELIVERED")
            self.assertEqual(spy.calls, [])


class TestReworkAndCap(unittest.TestCase):
    def test_rework_twice_then_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(verdicts={1: "REVISE", 2: "REVISE", 3: "PASS"}))
            status = ctrl.run()
            self.assertEqual(status, "DELIVERED")
            state = read_state(ctrl.run_dir)
            self.assertEqual(state["round"], 3)
            self.assertEqual(state["reviews"], {"1": "REVISE", "2": "REVISE", "3": "PASS"})
            for rnd in (1, 2, 3):
                self.assertTrue((Path(ctrl.run_dir) / f"review/04_review_round{rnd}.md").exists())
            events = [e["event"] for e in read_log(ctrl.run_dir)]
            self.assertEqual(events.count("rework"), 2)

    def test_third_round_revise_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(verdicts={1: "REVISE", 2: "REVISE", 3: "REVISE"}))
            status = ctrl.run()
            self.assertEqual(status, "FAILED")
            state = read_state(ctrl.run_dir)
            self.assertEqual(state["status"], "FAILED")
            self.assertEqual(state["round"], 3)
            final = (Path(ctrl.run_dir) / "FINAL_STATUS.md").read_text(encoding="utf-8")
            self.assertIn("FAILED", final)
            self.assertIn("不得作为合格报告交付", final)
            self.assertIn("failed", [e["event"] for e in read_log(ctrl.run_dir)])


class TestQualityIndependentOfScreen(unittest.TestCase):
    def test_bond_screen_fails_but_quality_pass_delivers(self):
        """质量审核 PASS ≠ 发行条件通过：案例B条件不满足，正确揭示的报告仍可交付。"""
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(), company="hongyuan_textile.json",
                                   bond="hongyuan_bond.json")
            status = ctrl.run()
            self.assertEqual(status, "DELIVERED")
            final = (Path(ctrl.run_dir) / "FINAL_STATUS.md").read_text(encoding="utf-8")
            self.assertIn("PASS", final)
            self.assertIn("不满足", final)
            self.assertIn("0.45", final)


class TestFailureHonesty(unittest.TestCase):
    def test_cli_failure_recorded_not_faked(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(fail_on={"check"}))
            status = ctrl.run()
            self.assertEqual(status, "PAUSED")
            log = read_log(ctrl.run_dir)
            failures = [e for e in log if e["event"] == "agent_failed"]
            self.assertEqual(len(failures), 2)  # 首次 + 1 次重试
            self.assertEqual(failures[0]["exit_code"], 1)
            self.assertNotIn("delivered", [e["event"] for e in log])
            ev = json.loads((Path(ctrl.run_dir) / "evidence" / "check.json").read_text(encoding="utf-8"))
            self.assertFalse(ev["ok"])

    def test_missing_artifacts_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(skip_artifacts={"analyze"}))
            status = ctrl.run()
            self.assertEqual(status, "PAUSED")
            failures = [e for e in read_log(ctrl.run_dir) if e["event"] == "agent_failed"]
            self.assertEqual(len(failures), 2)
            self.assertIn("产物缺失", failures[0]["error"])

    def test_gate_rejected_pauses(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(), prompter=lambda m: False)
            status = ctrl.run()
            self.assertEqual(status, "PAUSED")
            self.assertIn("拒绝", read_state(ctrl.run_dir)["pause_reason"])


class TestIntegrityProtection(unittest.TestCase):
    def test_input_tamper_detected(self):
        def tamper(run_dir):
            state = json.loads((Path(run_dir) / "state.json").read_text(encoding="utf-8"))
            p = Path(state["company_path"])
            os.chmod(p, 0o644)  # 模拟恶意 Agent 试图恢复写权限
            p.write_text(p.read_text(encoding="utf-8").replace("48000", "48001"), encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            ctrl = make_controller(tmp, MockInvoker(tamper=tamper))
            status = ctrl.run()
            self.assertEqual(status, "PAUSED")
            self.assertIn("被修改", read_state(ctrl.run_dir)["pause_reason"])

    def test_kb_readonly_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp) / "regulations.json"
            kb.write_text(json.dumps({"version": 1, "items": []}, ensure_ascii=False), encoding="utf-8")

            def tamper(run_dir):
                os.chmod(kb, 0o644)
                kb.write_text(json.dumps({"version": 99, "items": []}), encoding="utf-8")

            ctrl = make_controller(tmp, MockInvoker(tamper=tamper), kb=kb)
            status = ctrl.run()
            self.assertEqual(status, "PAUSED")
            self.assertIn("知识库被修改", read_state(ctrl.run_dir)["pause_reason"])


class TestResume(unittest.TestCase):
    def test_resume_skips_completed_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            invoker1 = MockInvoker(fail_on={"check"})
            ctrl = make_controller(tmp, invoker1)
            self.assertEqual(ctrl.run(), "PAUSED")
            self.assertEqual(invoker1.calls.count("bond-regulatory-researcher"), 2)

            invoker2 = MockInvoker()
            resumed = RunController(ctrl.run_dir, invoker=invoker2, prompter=lambda m: True)
            status = resumed.run()
            self.assertEqual(status, "DELIVERED")
            # calc 与 analyze 未重复执行（断点恢复）
            self.assertNotIn("bond-financial-analyst", invoker2.calls)
            self.assertEqual(invoker2.calls.count("bond-regulatory-researcher"), 1)
            state = read_state(ctrl.run_dir)
            calc_entries = [h for h in state["history"] if h["step"] == "calc"]
            self.assertEqual(len(calc_entries), 1)


if __name__ == "__main__":
    unittest.main()
