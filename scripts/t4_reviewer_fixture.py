"""T4 审核员把关演示（阶段7）：把含【故意注入数字错误】的报告喂给真实独立审核员 Agent。

明确标注：本演示的 fixture 由真实交付产物复制并人为注入一处错数（覆盖倍数 7.67 → 12.00），
用于验证审核员能否发现并出具 REVISE；除此之外的底稿/清单/分析均为真实产物复制。
这不是自然发生的审核返工，真实返工记录见各运行 run_log.jsonl 的 rework 事件。

运行（消耗 1 次真实审核员调用，约 30 秒）：
  python3 scripts/t4_reviewer_fixture.py
产物：outputs/t4_reviewer_fixture_<日期>/（fixture + review/ + evidence.json）
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src import runner  # noqa: E402
from src import evidence_check as ec  # noqa: E402

SOURCE_RUN = PROJECT_ROOT / "outputs" / "run-20261219-201709"
FIXTURE = PROJECT_ROOT / "outputs" / f"t4_reviewer_fixture_{datetime.now().strftime('%Y%m%d')}"

# 故意注入的错误（真实底稿为 7.67 倍 / 7.6719576719576725）
INJECTED_ERRORS = {"7.67": "12.00"}


def build_fixture():
    if FIXTURE.exists():
        shutil.rmtree(FIXTURE)
    for sub in ("calc", "checks", "analysis", "report", "review", "logs_raw"):
        (FIXTURE / sub).mkdir(parents=True, exist_ok=True)
    for rel in ("calc/calc_results.json", "calc/working_paper.csv",
                "checks/02_checks.json", "checks/02_regulatory_checklist.md",
                "analysis/01_financial_analysis.md"):
        shutil.copy(SOURCE_RUN / rel, FIXTURE / rel)
    report = (SOURCE_RUN / "report" / "03_draft_report.md").read_text(encoding="utf-8")
    tampered = report
    for wrong, right in INJECTED_ERRORS.items():
        tampered = tampered.replace(wrong, right)
    (FIXTURE / "report" / "03_draft_report.md").write_text(tampered, encoding="utf-8")
    return tampered != report


def main():
    injected = build_fixture()
    print(f"fixture：{FIXTURE}（故意注入错数：{INJECTED_ERRORS}，已注入={injected}）")
    text = (PROJECT_ROOT / "prompts" / "step4_review.md").read_text(encoding="utf-8").strip()
    prompt = text.format(company_path=SOURCE_RUN / ".." / ".." / "data" / "companies" / "huaming_steel.json",
                         run_dir=FIXTURE, round=1,
                         sections_analyze="、".join(ec.REQUIRED_SECTIONS["analyze"]),
                         sections_write="、".join(ec.REQUIRED_SECTIONS["write"]))
    result = runner.real_cli_invoker("bond-independent-reviewer", prompt, FIXTURE)
    verdict, _ = None, None
    review_file = FIXTURE / "review" / "04_review_round1.md"
    if review_file.exists():
        verdict, _ = ec.parse_review_verdict(review_file.read_text(encoding="utf-8"))
    (FIXTURE / "evidence.json").write_text(json.dumps({
        "demo": "T4 审核员把关（fixture 故意注入错数 7.67→12.00，明确标注非自然返工）",
        "invocation": {k: result.get(k) for k in ("ok", "exit_code", "session_id", "duration_sec", "error")},
        "verdict": verdict, "at": runner.now_iso(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"调用结果：ok={result['ok']} exit={result.get('exit_code')} session={result.get('session_id')} 耗时={result.get('duration_sec')}s")
    print(f"审核员 VERDICT：{verdict}")
    print("PASS" if verdict == "REVISE" else "实际结果与预期不符（如实记录，不修改结论）")
    return 0 if verdict == "REVISE" else 1


if __name__ == "__main__":
    sys.exit(main())
