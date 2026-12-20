"""通用案例驱动 scripts/run_case.py 的断点匹配测试（不消耗会员额度）。"""

import json
import tempfile
import unittest
from pathlib import Path

import sys
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.run_case import find_resumable  # noqa: E402


def _mk_run(outputs, name, company_path, bond_path, status):
    d = Path(outputs) / name
    d.mkdir(parents=True)
    (d / "state.json").write_text(json.dumps(
        {"company_path": company_path, "bond_path": bond_path, "status": status},
        ensure_ascii=False), encoding="utf-8")
    return d


class TestFindResumable(unittest.TestCase):
    def test_picks_latest_matching_open_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            _mk_run(tmp, "run-1", "/x/huaming_steel.json", "/x/huaming_bond.json", "DELIVERED")
            _mk_run(tmp, "run-2", "/x/hongyuan_textile.json", "/x/hongyuan_bond.json", "PAUSED")
            _mk_run(tmp, "run-3", "/x/hongyuan_textile.json", "/x/hongyuan_bond.json", "IN_PROGRESS")
            _mk_run(tmp, "run-4", "/x/huaming_steel_missing_evidence.json", "/x/huaming_bond.json", "IN_PROGRESS")
            got = find_resumable(tmp, "hongyuan_textile.json", "hongyuan_bond.json")
            self.assertEqual(got.name, "run-3", "应取最近一个未完成的同案例运行")
            self.assertIs(find_resumable(tmp, "huaming_steel.json", "huaming_bond.json"), None,
                          "已交付案例不应再续跑")

    def test_same_company_different_bond_not_reused(self):
        """同一企业、不同发行方案不得错误复用运行结果（要求6回归）。"""
        with tempfile.TemporaryDirectory() as tmp:
            _mk_run(tmp, "run-1", "/x/huaming_steel.json", "/x/huaming_bond.json", "PAUSED")
            self.assertIsNone(find_resumable(tmp, "huaming_steel.json", "huaming_bond_v2.json"),
                              "债券参数不同的方案绝不匹配既有运行")
            self.assertEqual(find_resumable(tmp, "huaming_steel.json", "huaming_bond.json").name, "run-1")

    def test_missing_outputs_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(find_resumable(Path(tmp) / "nope", "a.json", "b.json"))


if __name__ == "__main__":
    unittest.main()
