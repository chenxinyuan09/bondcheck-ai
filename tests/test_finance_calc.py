"""finance_calc 单元测试。

预期值全部为独立手工验算结果（见各测试注释），不调用被测函数生成预期。
基准数据（单位万元）：
  2022: 资产50000 负债30000 净资产20000 流动资产25000 流动负债15000 存货8000
        收入100000 成本80000 净利润10000 可分配利润8000 经营现金流12000
  2023: 55000 / 31500 / 23500 / 27000 / 16000 / 8500 / 110000 / 87000 / 12000 / 9000 / 13000
  2024: 60000 / 33000 / 27000 / 30000 / 17000 / 9000 / 120000 / 93000 / 15000 / 11000 / 14000
"""

import csv
import json
import os
import tempfile
import unittest

from src import finance_calc as fc


def make_company(financials=None):
    return {
        "company_name": "测试制造有限公司",
        "currency_unit": "万元",
        "distributable_profit_basis": "合并报表口径可供分配利润（测试）",
        "financials": financials if financials is not None else [
            {"year": 2022, "total_assets": 50000, "total_liabilities": 30000, "net_assets": 20000,
             "current_assets": 25000, "current_liabilities": 15000, "inventory": 8000,
             "operating_revenue": 100000, "operating_cost": 80000,
             "net_profit": 10000, "distributable_profit": 8000, "operating_cash_flow": 12000},
            {"year": 2023, "total_assets": 55000, "total_liabilities": 31500, "net_assets": 23500,
             "current_assets": 27000, "current_liabilities": 16000, "inventory": 8500,
             "operating_revenue": 110000, "operating_cost": 87000,
             "net_profit": 12000, "distributable_profit": 9000, "operating_cash_flow": 13000},
            {"year": 2024, "total_assets": 60000, "total_liabilities": 33000, "net_assets": 27000,
             "current_assets": 30000, "current_liabilities": 17000, "inventory": 9000,
             "operating_revenue": 120000, "operating_cost": 93000,
             "net_profit": 15000, "distributable_profit": 11000, "operating_cash_flow": 14000},
        ],
    }


def make_bond():
    return {"bond_name": "测试债券", "face_value_total": 50000,
            "coupon_rate_percent": 3.75, "term_years": 5, "use_of_proceeds": "补充流动资金"}


def indicator_map(result, year):
    return {i["code"]: i for i in next(b for b in result["yearly"] if b["year"] == year)["indicators"]}


class TestInterestAndCoverage(unittest.TestCase):
    def test_annual_interest(self):
        # 手算：50000 万元 × 3.75% = 1875 万元
        self.assertEqual(fc.annual_interest(50000, 3.75), 1875.0)

    def test_coverage(self):
        # 手算：平均可分配利润 = (8000+9000+11000)/3 = 9333.333... 万元
        #       覆盖倍数 = 9333.333.../1875 = 4.977777...
        avg, interest, multiple, note = fc.compute_coverage([8000, 9000, 11000], 50000, 3.75)
        self.assertAlmostEqual(avg, 28000 / 3)
        self.assertEqual(interest, 1875.0)
        self.assertAlmostEqual(multiple, (28000 / 3) / 1875)
        self.assertEqual(note, "")

    def test_coverage_meets_threshold(self):
        result = fc.compute_all(make_company(), make_bond())
        self.assertTrue(result["coverage"]["meets_threshold"])


class TestYearlyIndicators(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = fc.compute_all(make_company(), make_bond())

    def test_current_ratio_2022(self):
        # 手算：25000/15000 = 1.666666...
        ind = indicator_map(self.result, 2022)["current_ratio"]
        self.assertAlmostEqual(ind["value"], 5 / 3)
        self.assertEqual(ind["display"], "1.67")
        self.assertEqual(ind["unit"], "倍")

    def test_quick_ratio_2022(self):
        # 手算：(25000-8000)/15000 = 1.133333...
        ind = indicator_map(self.result, 2022)["quick_ratio"]
        self.assertAlmostEqual(ind["value"], 17 / 15)

    def test_debt_ratio_2022(self):
        # 手算：30000/50000 = 60%
        ind = indicator_map(self.result, 2022)["debt_ratio"]
        self.assertAlmostEqual(ind["value"], 60.0)
        self.assertEqual(ind["display"], "60.00")
        self.assertEqual(ind["unit"], "%")

    def test_gross_and_net_margin_2022(self):
        # 手算：毛利率 (100000-80000)/100000=20%；净利率 10000/100000=10%
        m = indicator_map(self.result, 2022)
        self.assertAlmostEqual(m["gross_margin"]["value"], 20.0)
        self.assertAlmostEqual(m["net_margin"]["value"], 10.0)

    def test_roe_and_ocf_2022(self):
        # 手算：ROE 10000/20000=50%；经营现金流动负债比 12000/15000=80%
        m = indicator_map(self.result, 2022)
        self.assertAlmostEqual(m["roe"]["value"], 50.0)
        self.assertAlmostEqual(m["ocf_to_cl"]["value"], 80.0)

    def test_revenue_growth(self):
        # 手算：2023 年 (110000-100000)/100000=10.00%；2024 年 (120000-110000)/110000=9.0909...%
        m2023 = indicator_map(self.result, 2023)
        m2024 = indicator_map(self.result, 2024)
        self.assertAlmostEqual(m2023["revenue_growth"]["value"], 10.0)
        self.assertAlmostEqual(m2024["revenue_growth"]["value"], 100 / 11)
        self.assertEqual(m2024["revenue_growth"]["display"], "9.09")

    def test_growth_base_year_absent(self):
        # 2022 年为基期，无增长率
        ind = indicator_map(self.result, 2022)
        self.assertNotIn("revenue_growth", ind)
        self.assertNotIn("net_profit_growth", ind)


class TestGrowthEdgeCases(unittest.TestCase):
    def test_zero_previous(self):
        # 手算口径：上年为 0，增长率不适用
        value, note = fc.growth_rate(0, 5000)
        self.assertIsNone(value)
        self.assertIn("不适用", note)

    def test_loss_to_profit(self):
        # 手算口径：上年 -5000、本年 3000，扭亏为盈，不得输出 misleading 增长率
        value, note = fc.growth_rate(-5000, 3000)
        self.assertIsNone(value)
        self.assertIn("扭亏为盈", note)

    def test_both_negative(self):
        # 手算：上年 -10000、本年 -4000，按 |上年| 计 ( -4000+10000 )/10000 = 0.6（亏损收窄 60%）
        value, note = fc.growth_rate(-10000, -4000)
        self.assertAlmostEqual(value, 0.6)
        self.assertIn("收窄", note)

    def test_normal_positive(self):
        # 手算：(12000-10000)/10000 = 0.2
        value, note = fc.growth_rate(10000, 12000)
        self.assertAlmostEqual(value, 0.2)
        self.assertEqual(note, "")


class TestZeroDenominatorAndNegativeEquity(unittest.TestCase):
    def test_zero_current_liabilities(self):
        # 流动负债为 0：流动比率/速动比率/现金流动负债比不适用，不得除零
        rec = {"year": 2024, "total_assets": 60000, "total_liabilities": 33000, "net_assets": 27000,
               "current_assets": 30000, "current_liabilities": 0, "inventory": 9000,
               "operating_revenue": 120000, "operating_cost": 93000,
               "net_profit": 15000, "distributable_profit": 11000, "operating_cash_flow": 14000}
        inds = {i["code"]: i for i in fc.compute_yearly_indicators(rec)}
        self.assertIsNone(inds["current_ratio"]["value"])
        self.assertIsNone(inds["quick_ratio"]["value"])
        self.assertIsNone(inds["ocf_to_cl"]["value"])
        self.assertIn("分母为 0", inds["current_ratio"]["note"])

    def test_negative_equity_roe(self):
        # 净资产为 -5000：资不抵债，ROE 不适用
        rec = {"year": 2024, "total_assets": 40000, "total_liabilities": 45000, "net_assets": -5000,
               "current_assets": 20000, "current_liabilities": 10000, "inventory": 5000,
               "operating_revenue": 80000, "operating_cost": 70000,
               "net_profit": -2000, "distributable_profit": -3000, "operating_cash_flow": 1000}
        inds = {i["code"]: i for i in fc.compute_yearly_indicators(rec)}
        self.assertIsNone(inds["roe"]["value"])
        self.assertIn("不适用", inds["roe"]["note"])

    def test_negative_profit_values_allowed(self):
        # 净利润为负时指标照常计算（不得报错或输出 None）
        rec = {"year": 2024, "total_assets": 60000, "total_liabilities": 33000, "net_assets": 27000,
               "current_assets": 30000, "current_liabilities": 17000, "inventory": 9000,
               "operating_revenue": 120000, "operating_cost": 100000,
               "net_profit": -5000, "distributable_profit": -2000, "operating_cash_flow": -8000}
        inds = {i["code"]: i for i in fc.compute_yearly_indicators(rec)}
        self.assertAlmostEqual(inds["net_margin"]["value"], -5000 / 120000 * 100)
        self.assertAlmostEqual(inds["ocf_to_cl"]["value"], -8000 / 17000 * 100)


class TestWorkingPaper(unittest.TestCase):
    def test_csv_content(self):
        result = fc.compute_all(make_company(), make_bond())
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "working_paper.csv")
            fc.write_working_paper_csv(result, path)
            with open(path, encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
        self.assertEqual(rows[0], ["区块", "年份", "项目", "公式", "代入值/原始输入", "结果(展示值)", "单位", "备注"])
        sections = {r[0] for r in rows[1:]}
        self.assertIn("原始输入", sections)
        self.assertIn("财务指标", sections)
        self.assertIn("覆盖倍数测算", sections)
        self.assertIn("勾稽校验", sections)
        # 原始输入行数 = 3 年 × 11 个科目
        self.assertEqual(sum(1 for r in rows[1:] if r[0] == "原始输入"), 33)
        # 底稿含公式与单位，便于人工复核
        ratio_row = next(r for r in rows if r[2] == "流动比率" and r[1] == "2022")
        self.assertEqual(ratio_row[3], "流动资产/流动负债")
        self.assertEqual(ratio_row[4], "25000/15000")
        self.assertEqual(ratio_row[6], "倍")
        # 覆盖倍数行（手算 4.98 倍）
        cov_row = next(r for r in rows if r[2] == "可分配利润覆盖倍数")
        self.assertEqual(cov_row[5], "4.98")

    def test_full_precision_kept(self):
        # 全精度保留：内部值不等于两位小数展示值
        result = fc.compute_all(make_company(), make_bond())
        ind = indicator_map(result, 2022)["current_ratio"]
        self.assertNotAlmostEqual(ind["value"], float(ind["display"]), places=6)

    def test_json_serializable(self):
        result = fc.compute_all(make_company(), make_bond())
        text = json.dumps(result, ensure_ascii=False)
        self.assertIn("可分配利润覆盖倍数", text)


if __name__ == "__main__":
    unittest.main()
