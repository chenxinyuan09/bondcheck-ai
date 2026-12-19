"""监管知识库（knowledge/regulations.json）完整性、条款对应性与判定边界测试。

背景：知识库全部条目于 2026-12-19 经官方渠道逐字核验（证据见 knowledge/sources.md）。
本测试不访问网络，仅校验：
1. KB 结构/schema 完整性（必填字段、类别集合、数值阈值白名单、核验日期）；
2. 类别纪律（法定发行条件/禁止情形为硬性门槛；程序/材料要求 unknown 不阻断；
   风险关注 statutory=false 且无阈值，不得作为法定门槛）；
3. 用确定性的 mini 评估器（规则为 KB standard 字段的可执行化，仅供测试）
   核对三个模拟案例 A / A2 / B 的预期判定，并独立手工复核覆盖倍数。

mini 评估器不是正式运行组件：正式运行由监管研究员 Agent 依据 KB 逐条判定。
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from src import finance_calc as fc
from src.runner import PROJECT_ROOT, RunController

KB_PATH = PROJECT_ROOT / "knowledge" / "regulations.json"
DATA = PROJECT_ROOT / "data"

CATEGORIES = {"法定发行条件", "禁止情形", "程序要求", "申报材料要求", "风险关注"}
REQUIRED_FIELDS = ("id", "category", "statutory", "title", "issuer", "doc_no",
                   "article", "quote", "summary", "standard", "evidence_required",
                   "threshold", "official_url", "verified_at", "note")
GATE_CATEGORIES = ("法定发行条件", "禁止情形")  # 参与整体初筛结论的类别


def load_kb():
    return json.loads(KB_PATH.read_text(encoding="utf-8"))


def mini_assess(company_path, bond_path):
    """确定性 mini 评估器：规则取自 KB v1.0.0 standard 字段的可执行化表述。

    返回 (items, conclusion)。仅用于测试 KB 判定边界，非正式运行组件。
    """
    company = json.loads(Path(company_path).read_text(encoding="utf-8"))
    bond = json.loads(Path(bond_path).read_text(encoding="utf-8"))
    calc = fc.compute_all(company, bond)
    cov = calc["coverage"]
    items = {}

    # SEC-15-1 组织机构：证明缺失→unknown；存在董事缺位等治理瑕疵→unknown（提示核实）；否则 pass
    org = company["org_status"]
    if not org.get("evidence_provided"):
        items["SEC-15-1"] = "unknown"
    elif "缺位" in org.get("description", ""):
        items["SEC-15-1"] = "unknown"
    else:
        items["SEC-15-1"] = "pass"

    # SEC-15-2 覆盖倍数：Python 确定性计算（可分配利润，不得以净利润替代）
    items["SEC-15-2"] = "pass" if cov["meets_threshold"] else "fail"

    # CB-222-14-3 资产负债结构与现金流量（定性，无量化法定门槛）：
    # 末年资产负债率>65% 或 经营现金流<0 → unknown（存疑保守处理）；否则 pass
    fin = sorted(company["financials"], key=lambda r: r["year"])
    last = fin[-1]
    lev = last["total_liabilities"] / last["total_assets"] * 100
    if lev > 65 or last["operating_cash_flow"] < 0:
        items["CB-222-14-3"] = "unknown"
    else:
        items["CB-222-14-3"] = "pass"

    # SEC-15-3 国务院其他条件：以知识库覆盖范围为限 → pass
    items["SEC-15-3"] = "pass"

    # SEC-15-YT / CB-222-13 募集资金用途：含"弥补亏损"→fail；否则 pass
    use = bond.get("use_of_proceeds", "")
    items["SEC-15-YT"] = "fail" if "弥补亏损" in use else "pass"
    items["CB-222-13"] = items["SEC-15-YT"]

    # SEC-17-1 违约继续状态：以结构化 status 字段为准——
    # continuing（继续状态）→fail；证明缺失或无法核实→unknown；
    # none（含历史逾期已结清，如宏远案例）→pass：历史逾期已结清≠仍处于继续状态，不触发第十七条
    dft = company["existing_defaults"]
    if not dft.get("evidence_provided") or dft.get("status") == "unknown":
        items["SEC-17-1"] = "unknown"
    elif dft.get("status") in ("continuing", "继续状态"):
        items["SEC-17-1"] = "fail"
    else:
        items["SEC-17-1"] = "pass"

    # SEC-17-2 擅自改变历史募资用途：有变更事实→fail；无法核实→unknown；否则 pass
    chg = company["historical_proceeds_changes"]
    if not chg.get("evidence_provided") or chg.get("has_changes") == "unknown":
        items["SEC-17-2"] = "unknown"
    elif chg.get("has_changes") is True:
        items["SEC-17-2"] = "fail"
    else:
        items["SEC-17-2"] = "pass"

    # 程序/材料要求：unknown 但不阻断初筛结论
    items["CB-222-14-2"] = "unknown"  # 注册制程序：程序性待办
    items["SEC-16"] = "unknown"       # 申报材料清单：材料齐备性提示
    items["CB-222-16"] = "pass"       # 本项目限定面向专业投资者参与认购

    gate_results = [r for k, r in items.items()
                    if kb_category(k) in GATE_CATEGORIES]
    if "fail" in gate_results:
        conclusion = "未通过初筛"
    elif "unknown" in gate_results:
        conclusion = "待核实"
    else:
        conclusion = "通过"
    return items, conclusion


_KB_CACHE = {}


def kb_category(item_id):
    if not _KB_CACHE:
        _KB_CACHE.update({it["id"]: it["category"] for it in load_kb()["items"]})
    return _KB_CACHE[item_id]


class TestKbSchema(unittest.TestCase):
    def test_required_fields_and_unique_ids(self):
        kb = load_kb()
        self.assertEqual(kb["version"], "1.0.0")
        self.assertTrue(kb.get("scope"))
        items = kb["items"]
        ids = [it["id"] for it in items]
        self.assertEqual(len(ids), len(set(ids)), "条目 id 必须唯一")
        for it in items:
            for field in REQUIRED_FIELDS:
                self.assertIn(field, it, f"{it.get('id')} 缺少字段 {field}")

    def test_category_taxonomy_counts(self):
        items = load_kb()["items"]
        counts = {}
        for it in items:
            self.assertIn(it["category"], CATEGORIES)
            self.assertIsInstance(it["statutory"], bool)
            counts[it["category"]] = counts.get(it["category"], 0) + 1
        # 类别纪律锚定：法定条件6 / 禁止2 / 程序2 / 材料1 / 风险4（改动须同步更新 CHANGELOG）
        self.assertEqual(counts, {"法定发行条件": 6, "禁止情形": 2, "程序要求": 2,
                                  "申报材料要求": 1, "风险关注": 4})

    def test_statutory_items_have_official_source(self):
        for it in load_kb()["items"]:
            if it["category"] == "风险关注":
                continue
            self.assertTrue(it["quote"], f"{it['id']} 缺少官方原文")
            self.assertTrue(it["official_url"].startswith("https://"), f"{it['id']} 官方URL非法")
            self.assertTrue(it["evidence_required"], f"{it['id']} 缺少所需证明材料")
            self.assertEqual(it["verified_at"], "2026-12-19", f"{it['id']} 核验日期缺失")

    def test_risk_items_are_not_statutory_thresholds(self):
        for it in load_kb()["items"]:
            if it["category"] == "风险关注":
                self.assertFalse(it["statutory"], f"{it['id']} 风险关注不得为法定依据")
                self.assertIsNone(it["threshold"], f"{it['id']} 风险关注不得设法定阈值")
                self.assertIsNone(it["quote"])

    def test_threshold_whitelist(self):
        """数值阈值白名单：法定且带阈值的条目恰好为 1.0（面向专业投资者）与 1.5（面向普通投资者，非本项目门槛）。"""
        got = {it["id"]: it["threshold"] for it in load_kb()["items"]
               if it["statutory"] and it["threshold"] is not None}
        self.assertEqual(got, {"SEC-15-2": 1.0, "CB-222-16": 1.5})

    def test_sec15_2_no_netprofit_substitution(self):
        sec152 = next(it for it in load_kb()["items"] if it["id"] == "SEC-15-2")
        self.assertIn("可分配利润", sec152["quote"])
        self.assertIn("净利润", sec152["standard"])
        self.assertIn("替代", sec152["standard"], "必须明示不得以净利润替代可分配利润")

    def test_sec17_1_distinguishes_continuing_default(self):
        sec171 = next(it for it in load_kb()["items"] if it["id"] == "SEC-17-1")
        self.assertIn("继续状态", sec171["quote"] + sec171["standard"])
        self.assertIn("已结清", sec171["standard"], "必须区分历史逾期已结清与仍处于继续状态的违约")


class TestCaseExpectations(unittest.TestCase):
    """三个模拟案例的预期判定核对（mini 评估器，规则源自 KB standard）。"""

    def test_case_a_passes(self):
        items, conclusion = mini_assess(DATA / "companies" / "huaming_steel.json",
                                        DATA / "bonds" / "huaming_bond.json")
        self.assertEqual(conclusion, "通过")
        self.assertEqual(items["SEC-15-1"], "pass")
        self.assertEqual(items["SEC-15-2"], "pass")
        self.assertEqual(items["CB-222-14-3"], "pass")
        self.assertEqual(items["SEC-17-1"], "pass")
        self.assertEqual(items["SEC-17-2"], "pass")

    def test_case_a2_unknown_blocks_pass(self):
        """A2 与 A 财务完全相同，但三项监管证明缺失 → 关键条件 unknown，不得判定通过。"""
        items, conclusion = mini_assess(
            DATA / "companies" / "huaming_steel_missing_evidence.json",
            DATA / "bonds" / "huaming_bond.json")
        self.assertEqual(conclusion, "待核实")
        self.assertEqual(items["SEC-15-1"], "unknown")
        self.assertEqual(items["SEC-17-1"], "unknown")
        self.assertEqual(items["SEC-17-2"], "unknown")
        self.assertEqual(items["SEC-15-2"], "pass", "财务达标事实不变，覆盖倍数仍满足")

    def test_case_b_fails_coverage(self):
        items, conclusion = mini_assess(DATA / "companies" / "hongyuan_textile.json",
                                        DATA / "bonds" / "hongyuan_bond.json")
        self.assertEqual(conclusion, "未通过初筛")
        self.assertEqual(items["SEC-15-2"], "fail")
        self.assertEqual(items["CB-222-14-3"], "unknown", "资产负债率67%>65%且现金流为负，定性条件存疑")
        self.assertEqual(items["SEC-15-1"], "unknown", "董事缺位为治理瑕疵，提示核实")
        # 边界：银行借款利息逾期15天已结清 ≠ 仍处于继续状态的违约 → 不触发第十七条
        self.assertEqual(items["SEC-17-1"], "pass")

    def test_continuing_default_is_fail_boundary(self):
        """判定边界：仍处于继续状态的违约 → fail（与历史逾期已结清的 pass 严格区分）。"""
        company = json.loads(
            (DATA / "companies" / "huaming_steel.json").read_text(encoding="utf-8"))
        bond = json.loads((DATA / "bonds" / "huaming_bond.json").read_text(encoding="utf-8"))
        company["existing_defaults"] = {
            "status": "continuing",
            "description": "2025年已公开发行公司债券利息逾期未偿付，仍处于继续状态【测试构造】",
            "evidence_provided": True, "evidence_note": "测试构造",
        }
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / "c.json"
            bp = Path(tmp) / "b.json"
            cp.write_text(json.dumps(company, ensure_ascii=False), encoding="utf-8")
            bp.write_text(json.dumps(bond, ensure_ascii=False), encoding="utf-8")
            items, conclusion = mini_assess(cp, bp)
        self.assertEqual(items["SEC-17-1"], "fail")
        self.assertEqual(conclusion, "未通过初筛")

    def test_coverage_numbers_hand_verified(self):
        """独立手工验算（不引用被测函数结果）：A=7.67倍，B=0.45倍。"""
        a = json.loads((DATA / "companies" / "huaming_steel.json").read_text(encoding="utf-8"))
        ab = json.loads((DATA / "bonds" / "huaming_bond.json").read_text(encoding="utf-8"))
        ra = fc.compute_all(a, ab)
        self.assertAlmostEqual((42000 + 47000 + 56000) / 3,
                               ra["coverage"]["avg_distributable_profit_wan"], places=6)
        self.assertAlmostEqual(150000 * 4.2 / 100, ra["coverage"]["annual_interest_wan"], places=6)
        self.assertAlmostEqual(((42000 + 47000 + 56000) / 3) / (150000 * 4.2 / 100),
                               ra["coverage"]["coverage_multiple"], places=6)
        self.assertAlmostEqual(ra["coverage"]["coverage_multiple"], 7.67, places=2)

        b = json.loads((DATA / "companies" / "hongyuan_textile.json").read_text(encoding="utf-8"))
        bb = json.loads((DATA / "bonds" / "hongyuan_bond.json").read_text(encoding="utf-8"))
        rb = fc.compute_all(b, bb)
        self.assertAlmostEqual((5200 + 1800 - 2500) / 3,
                               rb["coverage"]["avg_distributable_profit_wan"], places=6)
        self.assertAlmostEqual(60000 * 5.5 / 100, rb["coverage"]["annual_interest_wan"], places=6)
        self.assertAlmostEqual(rb["coverage"]["coverage_multiple"], 0.45, places=2)
        self.assertFalse(rb["coverage"]["meets_threshold"])


class TestRunnerKbInterface(unittest.TestCase):
    def test_new_run_records_kb_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb_copy = Path(tmp) / "regulations.json"
            shutil.copy(KB_PATH, kb_copy)
            c = DATA / "companies" / "huaming_steel.json"
            b = DATA / "bonds" / "huaming_bond.json"
            tc, tb = Path(tmp) / c.name, Path(tmp) / b.name
            shutil.copy(c, tc)
            shutil.copy(b, tb)
            ctrl = RunController.new_run(tc, tb, outputs_root=Path(tmp) / "outputs",
                                         kb_path=kb_copy, prompter=lambda m: True)
            self.assertEqual(ctrl.state["kb"]["version"], "1.0.0")
            self.assertTrue(ctrl.state["kb"]["sha256"])


if __name__ == "__main__":
    unittest.main()
