"""validator 单元测试：资料缺失、非法数据、异常参数、勾稽关系与科目符号规则。"""

import copy
import os
import tempfile
import unittest

from src import validator as v


def make_company():
    return {
        "company_name": "测试制造有限公司",
        "currency_unit": "万元",
        "distributable_profit_basis": "合并报表口径可供分配利润（测试）",
        "financials": [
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


def messages(errors):
    return [e["message"] for e in errors]


class TestValidInput(unittest.TestCase):
    def test_company_passes(self):
        self.assertEqual(v.validate_company(make_company()), [])

    def test_bond_passes(self):
        self.assertEqual(v.validate_bond(make_bond()), [])


class TestMissingData(unittest.TestCase):
    def test_missing_field_with_year(self):
        data = make_company()
        del data["financials"][1]["net_profit"]
        errors = v.validate_company(data)
        self.assertTrue(any("net_profit" in e["where"] and "2023" in e["where"] for e in errors))

    def test_missing_distributable_profit_independent(self):
        # 净利润存在但缺少可分配利润：必须为独立字段，不得相互替代
        data = make_company()
        del data["financials"][0]["distributable_profit"]
        errors = v.validate_company(data)
        self.assertTrue(any("distributable_profit" in e["where"] for e in errors))

    def test_missing_profit_basis(self):
        data = make_company()
        del data["distributable_profit_basis"]
        errors = v.validate_company(data)
        self.assertTrue(any("distributable_profit_basis" in e["where"] for e in errors))

    def test_only_two_years(self):
        data = make_company()
        data["financials"] = data["financials"][:2]
        errors = v.validate_company(data)
        self.assertTrue(any("三年" in m for m in messages(errors)))


class TestYearMapping(unittest.TestCase):
    def test_duplicate_years(self):
        data = make_company()
        data["financials"][1]["year"] = 2022
        errors = v.validate_company(data)
        self.assertTrue(any("重复" in m for m in messages(errors)))

    def test_non_consecutive_years(self):
        data = make_company()
        data["financials"][2]["year"] = 2025
        errors = v.validate_company(data)
        self.assertTrue(any("连续" in m for m in messages(errors)))

    def test_year_not_integer(self):
        data = make_company()
        data["financials"][0]["year"] = "2022"
        errors = v.validate_company(data)
        self.assertTrue(any("year" in e["where"] for e in errors))


class TestIllegalValues(unittest.TestCase):
    def test_string_amount(self):
        data = make_company()
        data["financials"][0]["total_assets"] = "五亿"
        errors = v.validate_company(data)
        self.assertTrue(any("数字" in m for m in messages(errors)))

    def test_bool_amount_rejected(self):
        data = make_company()
        data["financials"][0]["net_profit"] = True
        errors = v.validate_company(data)
        self.assertTrue(any("数字" in m for m in messages(errors)))

    def test_negative_assets_rejected(self):
        data = make_company()
        data["financials"][0]["total_assets"] = -100
        errors = v.validate_company(data)
        self.assertTrue(any("正数" in m for m in messages(errors)))

    def test_negative_current_assets_rejected(self):
        data = make_company()
        data["financials"][0]["current_assets"] = -1
        errors = v.validate_company(data)
        self.assertTrue(any("流动资产" in m and "正数" in m for m in messages(errors)))

    def test_wrong_currency_unit(self):
        data = make_company()
        data["currency_unit"] = "元"
        errors = v.validate_company(data)
        self.assertTrue(any("万元" in m for m in messages(errors)))

    def test_multiple_errors_collected(self):
        data = make_company()
        data["financials"][0]["total_assets"] = -1
        data["financials"][1]["net_profit"] = "abc"
        errors = v.validate_company(data)
        self.assertGreaterEqual(len(errors), 2)


class TestNegativeAllowed(unittest.TestCase):
    def test_negative_net_profit_ok(self):
        data = make_company()
        data["financials"][1]["net_profit"] = -5000
        self.assertEqual(v.validate_company(data), [])

    def test_negative_operating_cash_flow_ok(self):
        data = make_company()
        data["financials"][2]["operating_cash_flow"] = -8000
        self.assertEqual(v.validate_company(data), [])

    def test_negative_distributable_profit_ok(self):
        data = make_company()
        data["financials"][0]["distributable_profit"] = -3000
        self.assertEqual(v.validate_company(data), [])

    def test_negative_net_assets_ok(self):
        # 资不抵债是有效风险信号，数据合法；同步保持勾稽关系（30000=35000-5000）
        data = make_company()
        data["financials"][0]["total_assets"] = 30000
        data["financials"][0]["total_liabilities"] = 35000
        data["financials"][0]["net_assets"] = -5000
        self.assertEqual(v.validate_company(data), [])


class TestCrossChecks(unittest.TestCase):
    def test_inventory_exceeds_current_assets(self):
        data = make_company()
        data["financials"][0]["inventory"] = 30000
        errors = v.validate_company(data)
        self.assertTrue(any("存货" in m for m in messages(errors)))

    def test_current_assets_exceed_total(self):
        data = make_company()
        data["financials"][0]["current_assets"] = 60000
        errors = v.validate_company(data)
        self.assertTrue(any("流动资产" in m for m in messages(errors)))

    def test_current_liabilities_exceed_total(self):
        data = make_company()
        data["financials"][0]["current_liabilities"] = 31000
        errors = v.validate_company(data)
        self.assertTrue(any("流动负债" in m for m in messages(errors)))


class TestIdentityCheck(unittest.TestCase):
    def test_identity_broken(self):
        data = make_company()
        data["financials"][0]["net_assets"] = 10000  # 50000 ≠ 30000+10000
        errors = v.validate_company(data)
        self.assertTrue(any("勾稽" in e["where"] and "2022" in e["where"] for e in errors))

    def test_identity_tolerates_rounding(self):
        data = make_company()
        data["financials"][0]["total_assets"] = 50000.004  # 差异 0.004 万元 < 0.01 容差
        self.assertEqual(v.validate_company(data), [])


class TestBondParams(unittest.TestCase):
    def test_zero_coupon_rate(self):
        bond = make_bond()
        bond["coupon_rate_percent"] = 0
        errors = v.validate_bond(bond)
        self.assertTrue(any("coupon_rate_percent" in e["where"] for e in errors))

    def test_negative_coupon_rate(self):
        bond = make_bond()
        bond["coupon_rate_percent"] = -1
        errors = v.validate_bond(bond)
        self.assertTrue(any("coupon_rate_percent" in e["where"] for e in errors))

    def test_rate_at_100_rejected(self):
        bond = make_bond()
        bond["coupon_rate_percent"] = 100
        errors = v.validate_bond(bond)
        self.assertTrue(any("coupon_rate_percent" in e["where"] for e in errors))

    def test_zero_face_value(self):
        bond = make_bond()
        bond["face_value_total"] = 0
        errors = v.validate_bond(bond)
        self.assertTrue(any("face_value_total" in e["where"] for e in errors))

    def test_term_not_integer(self):
        bond = make_bond()
        bond["term_years"] = "5"
        errors = v.validate_bond(bond)
        self.assertTrue(any("term_years" in e["where"] for e in errors))

    def test_missing_use_of_proceeds(self):
        bond = make_bond()
        del bond["use_of_proceeds"]
        errors = v.validate_bond(bond)
        self.assertTrue(any("use_of_proceeds" in e["where"] for e in errors))

    def test_missing_bond_name(self):
        bond = make_bond()
        bond["bond_name"] = ""
        errors = v.validate_bond(bond)
        self.assertTrue(any("bond_name" in e["where"] for e in errors))


class TestJsonLoading(unittest.TestCase):
    def test_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"company_name": "x",  broken')
            data, errors = v.load_json_file(path)
        self.assertIsNone(data)
        self.assertTrue(any("JSON" in m for m in messages(errors)))

    def test_valid_json_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ok.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"a": 1}')
            data, errors = v.load_json_file(path)
        self.assertEqual(data, {"a": 1})
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
