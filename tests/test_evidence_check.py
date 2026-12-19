"""evidence_check 单元测试。"""

import json
import tempfile
import unittest
from pathlib import Path

from src import evidence_check as ec


CALC = {"coverage": {"annual_interest_wan": 6300.0,
                     "avg_distributable_profit_wan": 48333.333333333336,
                     "coverage_multiple": 7.671957671957672}}

COMPANY = {"financials": [{"distributable_profit": 42000}, {"distributable_profit": 47000},
                          {"distributable_profit": 56000}]}
BOND = {"face_value_total": 150000, "coupon_rate_percent": 4.2}


class TestVerdict(unittest.TestCase):
    def test_pass(self):
        verdict, issues = ec.parse_review_verdict("VERDICT: PASS\n核对无误\n")
        self.assertEqual(verdict, "PASS")

    def test_revise_with_issues(self):
        verdict, issues = ec.parse_review_verdict("VERDICT: REVISE\n问题1：数字不符\n- 问题2")
        self.assertEqual(verdict, "REVISE")
        self.assertEqual(len(issues), 2)

    def test_bad_format(self):
        verdict, issues = ec.parse_review_verdict("结论：通过\n")
        self.assertIsNone(verdict)
        self.assertTrue(issues)


class TestSections(unittest.TestCase):
    def test_missing_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.md"
            p.write_text("## 财务状况分析\n内容\n", encoding="utf-8")
            missing = ec.check_md_sections(p, ec.REQUIRED_SECTIONS["analyze"])
        self.assertEqual(missing, ["## 风险识别"])


class TestChecksJson(unittest.TestCase):
    def test_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            p.write_text(json.dumps({"items": [{"id": "R1", "item": "x", "result": "unknown", "basis": "待核实"}]}),
                         encoding="utf-8")
            items, errors = ec.check_checks_json(p)
        self.assertEqual(errors, [])
        self.assertEqual(ec.count_check_results(items), {"pass": 0, "fail": 0, "unknown": 1})

    def test_invalid_result_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            p.write_text(json.dumps({"items": [{"id": "R1", "item": "x", "result": "通过", "basis": "b"}]}),
                         encoding="utf-8")
            _, errors = ec.check_checks_json(p)
        self.assertTrue(any("pass/fail/unknown" in e for e in errors))

    def test_missing_field_and_not_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "c.json"
            p.write_text(json.dumps({"items": [{"id": "R1"}]}), encoding="utf-8")
            _, errors = ec.check_checks_json(p)
        self.assertTrue(any("item" in e or "result" in e or "basis" in e for e in errors))


class TestReportCitesCalc(unittest.TestCase):
    def test_cites_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.md"
            p.write_text("覆盖倍数 7.67 倍，利息 6300.00 万元，平均可分配利润 48333.33 万元。", encoding="utf-8")
            missing = ec.report_cites_calc(p, CALC)
        self.assertEqual(missing, [])

    def test_missing_citation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.md"
            p.write_text("覆盖倍数约 7.7 倍。", encoding="utf-8")
            missing = ec.report_cites_calc(p, CALC)
        self.assertEqual(len(missing), 3)


class TestRecomputeCoverage(unittest.TestCase):
    def test_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "calc.json"
            p.write_text(json.dumps({"coverage": {"coverage_multiple": (145000 / 3) / 6300.0}}), encoding="utf-8")
            errors = ec.recompute_coverage(p, COMPANY, BOND)
        self.assertEqual(errors, [])

    def test_tampered(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "calc.json"
            p.write_text(json.dumps({"coverage": {"coverage_multiple": 99.0}}), encoding="utf-8")
            errors = ec.recompute_coverage(p, COMPANY, BOND)
        self.assertTrue(any("不一致" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
