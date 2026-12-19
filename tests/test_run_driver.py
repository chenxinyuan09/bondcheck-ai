"""案例A驱动脚本的闸门审批机制测试（全部使用 mock 调用器，不消耗会员额度）。

验证 scripts/run_case_a.py 的两道人工审批语义：
- 审批文件不存在 → GatePending 暂停（如实等待人工，绝不自动批准）；
- 写 yes → 批准通过且文件被消费（一次性）；写 no → 拒绝；
- 端到端（控制器 + 文件闸门）：未审批时中断、补写审批后续跑，步骤不重复执行。
"""

import json
import tempfile
import unittest
from pathlib import Path

import sys
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.run_case_a import GatePending, file_prompter, run_with_file_gates  # noqa: E402
from src.runner import RunController  # noqa: E402

from tests.test_runner_control import MockInvoker  # noqa: E402


class TestFilePrompter(unittest.TestCase):
    def test_missing_file_raises_gate_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "approval.txt"
            with self.assertRaises(GatePending):
                file_prompter(p)("请确认开始？")
            self.assertFalse(p.exists())

    def test_yes_approved_and_consumed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "approval.txt"
            p.write_text("yes", encoding="utf-8")
            self.assertTrue(file_prompter(p)("请确认开始？"))
            self.assertFalse(p.exists(), "审批必须一次性，文件读取后即删除")

    def test_no_rejected_and_consumed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "approval.txt"
            p.write_text("no", encoding="utf-8")
            self.assertFalse(file_prompter(p)("批准交付？"))
            self.assertFalse(p.exists())

    def test_garbage_raises_not_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "approval.txt"
            p.write_text("随便", encoding="utf-8")
            with self.assertRaises(GatePending):
                file_prompter(p)("请确认开始？")
            self.assertTrue(p.exists(), "无法识别的审批不应被消费")


class TestGateInterruptAndResume(unittest.TestCase):
    """未审批 → GatePending 中断（状态保持 IN_PROGRESS，记录 gate_pending）；
    补写审批后续跑 → 正常交付，且审批决定记入 run_log。"""

    def test_interrupt_then_resume(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            c = PROJECT_ROOT / "data" / "companies" / "huaming_steel.json"
            b = PROJECT_ROOT / "data" / "bonds" / "huaming_bond.json"
            tc, tb = tmp / c.name, tmp / b.name
            shutil.copy(c, tc)
            shutil.copy(b, tb)
            approval = tmp / "approval.txt"
            invoker = MockInvoker()
            ctrl = RunController.new_run(tc, tb, outputs_root=tmp / "outputs",
                                         invoker=invoker, prompter=file_prompter(approval))
            self.assertEqual(run_with_file_gates(ctrl), "PENDING_APPROVAL")
            state = json.loads((ctrl.run_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "IN_PROGRESS")
            self.assertIn("gate_pending", [json.loads(l)["event"]
                                           for l in (ctrl.run_dir / "run_log.jsonl")
                                           .read_text(encoding="utf-8").splitlines()])

            approval.write_text("yes", encoding="utf-8")
            invoker2 = MockInvoker()
            resumed = RunController(ctrl.run_dir, invoker=invoker2, prompter=file_prompter(approval))
            self.assertEqual(run_with_file_gates(resumed), "PENDING_APPROVAL",
                             "闸门2（批准交付）是独立的第二道人工审批，仍须人工确认")
            approval.write_text("yes", encoding="utf-8")
            resumed2 = RunController(ctrl.run_dir, invoker=invoker2, prompter=file_prompter(approval))
            status = resumed2.run()
            self.assertEqual(status, "DELIVERED")
            # 首次运行在闸门1即暂停：一个 Agent 都未调用；续跑完成后四 Agent 各调用一次
            self.assertEqual(invoker.calls, [])
            self.assertEqual(invoker2.calls, ["bond-financial-analyst", "bond-regulatory-researcher",
                                              "bond-report-writer", "bond-independent-reviewer"])


if __name__ == "__main__":
    unittest.main()
