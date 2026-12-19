"""财务指标与债券利息、可分配利润覆盖倍数计算（纯标准库）。

约定：
- 金额单位统一为万元；比例/利率单位为 %，比率/倍数单位为"倍"；
- 计算保留浮点全精度，仅展示时格式化为两位小数（fmt）；
- 增长率遇上年为 0、或上年为负而本年转正等情形时返回 None 并说明，避免误导性输出；
- 所有数字仅由本模块计算，Agent 只解读本模块产物。
"""

import csv
import json

COVERAGE_THRESHOLD = 1.0  # 面向专业投资者公开发行：最近三年平均可分配利润 ≥ 债券一年利息
# 依据（2026-12-19 经官方原文核验，见 knowledge/regulations.json SEC-15-2 / SEC-15-2 note）：
# 《证券法》第十五条第一款第(二)项"最近三年平均可分配利润足以支付公司债券一年的利息"；
# 《公司债券发行与交易管理办法》(证监会令第222号)第十四条第一款第(二)项同旨。
# 注意：面向普通投资者亦参与认购的更高标准为 1.5 倍（222号令第十六条），非本系统范围门槛。


def fmt(value, digits=2):
    """展示格式化：保留两位小数；None 显示为不适用。"""
    if value is None:
        return "不适用"
    return f"{value:.{digits}f}"


def growth_rate(previous, current):
    """同比增长率。返回 (value|None, note)。

    - 上年为 0：增长率无定义；
    - 上年为负、本年非负：扭亏为盈，百分比增长率无意义；
    - 两年均为负：按上年绝对值计算（正值=亏损收窄，负值=亏损扩大）。
    """
    if previous == 0:
        return None, "上年金额为 0，增长率不适用"
    if previous < 0:
        if current >= 0:
            return None, "上年为负、本年非负（扭亏为盈/由亏转平），百分比增长率无意义，不适用"
        return (current - previous) / abs(previous), "上年为负，按上年绝对值计算：正值=亏损收窄，负值=亏损扩大"
    return (current - previous) / previous, ""


def annual_interest(face_value_wan, coupon_rate_percent):
    """债券一年利息（万元）= 发行总额（面值） × 票面利率。"""
    if face_value_wan <= 0 or coupon_rate_percent <= 0:
        return None
    return face_value_wan * coupon_rate_percent / 100.0


def compute_coverage(distributable_profits, face_value_wan, coupon_rate_percent):
    """最近三年平均可分配利润、债券一年利息、覆盖倍数。返回 (avg, interest, multiple|None, note)。"""
    avg = sum(distributable_profits) / len(distributable_profits)
    interest = annual_interest(face_value_wan, coupon_rate_percent)
    if interest is None:
        return avg, None, None, "发行总额或票面利率非法，无法计算一年利息"
    return avg, interest, avg / interest, ""


def _indicator(code, label, formula, substitution, value, unit, note=""):
    return {
        "code": code, "label": label, "formula": formula, "substitution": substitution,
        "value": value, "display": fmt(value), "unit": unit, "note": note,
    }


def compute_yearly_indicators(record, previous=None):
    """计算单一年度的财务指标。previous 为上一年的记录（可选，用于增长率）。"""
    y = record["year"]
    ca, cl, inv = record["current_assets"], record["current_liabilities"], record["inventory"]
    ta, tl, na = record["total_assets"], record["total_liabilities"], record["net_assets"]
    rev, cost = record["operating_revenue"], record["operating_cost"]
    np_, dp, ocf = record["net_profit"], record["distributable_profit"], record["operating_cash_flow"]

    indicators = []

    if cl > 0:
        indicators.append(_indicator("current_ratio", "流动比率", "流动资产/流动负债",
                                     f"{ca}/{cl}", ca / cl, "倍"))
        indicators.append(_indicator("quick_ratio", "速动比率", "(流动资产-存货)/流动负债",
                                     f"({ca}-{inv})/{cl}", (ca - inv) / cl, "倍"))
        indicators.append(_indicator("ocf_to_cl", "经营现金流动负债比", "经营活动现金流量净额/流动负债",
                                     f"{ocf}/{cl}", ocf / cl * 100, "%"))
    else:
        for code, label, formula, subst in (
            ("current_ratio", "流动比率", "流动资产/流动负债", f"{ca}/{cl}"),
            ("quick_ratio", "速动比率", "(流动资产-存货)/流动负债", f"({ca}-{inv})/{cl}"),
            ("ocf_to_cl", "经营现金流动负债比", "经营活动现金流量净额/流动负债", f"{ocf}/{cl}"),
        ):
            indicators.append(_indicator(code, label, formula, subst, None, "倍" if code != "ocf_to_cl" else "%",
                                         "分母为 0，指标不适用"))

    indicators.append(_indicator("debt_ratio", "资产负债率", "负债总额/资产总额",
                                 f"{tl}/{ta}", tl / ta * 100, "%"))

    if rev > 0:
        indicators.append(_indicator("gross_margin", "毛利率", "(营业收入-营业成本)/营业收入",
                                     f"({rev}-{cost})/{rev}", (rev - cost) / rev * 100, "%"))
        indicators.append(_indicator("net_margin", "净利率", "净利润/营业收入",
                                     f"{np_}/{rev}", np_ / rev * 100, "%"))
    else:
        indicators.append(_indicator("gross_margin", "毛利率", "(营业收入-营业成本)/营业收入",
                                     f"({rev}-{cost})/{rev}", None, "%", "营业收入为 0，指标不适用"))
        indicators.append(_indicator("net_margin", "净利率", "净利润/营业收入",
                                     f"{np_}/{rev}", None, "%", "营业收入为 0，指标不适用"))

    if na > 0:
        indicators.append(_indicator("roe", "净资产收益率(ROE)", "净利润/净资产",
                                     f"{np_}/{na}", np_ / na * 100, "%"))
    else:
        indicators.append(_indicator("roe", "净资产收益率(ROE)", "净利润/净资产",
                                     f"{np_}/{na}", None, "%", "净资产非正，ROE 不适用（避免误导）"))

    if previous is not None:
        g_rev, n_rev = growth_rate(previous["operating_revenue"], rev)
        indicators.append(_indicator("revenue_growth", "营业收入增长率", "(本年-上年)/上年",
                                     f"({rev}-{previous['operating_revenue']})/{previous['operating_revenue']}",
                                     g_rev * 100 if g_rev is not None else None, "%", n_rev))
        g_np, n_np = growth_rate(previous["net_profit"], np_)
        indicators.append(_indicator("net_profit_growth", "净利润增长率", "(本年-上年)/上年",
                                     f"({np_}-{previous['net_profit']})/{previous['net_profit']}",
                                     g_np * 100 if g_np is not None else None, "%", n_np))
    return indicators


_SUBJECT_LABELS = {
    "total_assets": {"label": "资产总额"},
    "total_liabilities": {"label": "负债总额"},
    "net_assets": {"label": "所有者权益（净资产）"},
    "current_assets": {"label": "流动资产"},
    "current_liabilities": {"label": "流动负债"},
    "inventory": {"label": "存货"},
    "operating_revenue": {"label": "营业收入"},
    "operating_cost": {"label": "营业成本"},
    "net_profit": {"label": "净利润"},
    "distributable_profit": {"label": "可分配利润"},
    "operating_cash_flow": {"label": "经营活动现金流量净额"},
}


def compute_identity_checks(financials):
    """资产=负债+净资产勾稽检查（与 validator 同一容差，结果进底稿便于人工复核）。"""
    checks = []
    for record in financials:
        ta, tl, na = record["total_assets"], record["total_liabilities"], record["net_assets"]
        diff = abs(ta - tl - na)
        checks.append({
            "year": record["year"],
            "left": f"资产总额({ta})", "right": f"负债总额({tl})+净资产({na})",
            "diff_wan": diff, "ok": diff <= 0.01,
        })
    return checks


def compute_all(company, bond):
    """汇总计算。入参须先通过 validator.validate_company / validate_bond。"""
    financials = sorted(company["financials"], key=lambda r: r["year"])
    yearly = []
    for i, record in enumerate(financials):
        yearly.append({
            "year": record["year"],
            "raw_inputs": {k: {"label": _SUBJECT_LABELS[k]["label"], "value_wan": record[k]}
                           for k in _SUBJECT_LABELS},
            "indicators": compute_yearly_indicators(record, financials[i - 1] if i > 0 else None),
        })

    dps = [r["distributable_profit"] for r in financials]
    avg_dp, interest, multiple, note = compute_coverage(
        dps, bond["face_value_total"], bond["coupon_rate_percent"])

    return {
        "meta": {
            "company": company["company_name"],
            "currency_unit": company["currency_unit"],
            "years": [r["year"] for r in financials],
            "distributable_profit_basis": company["distributable_profit_basis"],
            "generated_by": "finance_calc.py",
        },
        "bond": {
            "bond_name": bond["bond_name"],
            "face_value_total_wan": bond["face_value_total"],
            "coupon_rate_percent": bond["coupon_rate_percent"],
            "term_years": bond["term_years"],
            "annual_interest_wan": interest,
        },
        "coverage": {
            "item_labels": {
                "avg_distributable_profit_wan": "最近三年平均可分配利润",
                "annual_interest_wan": "债券一年利息",
                "coverage_multiple": "可分配利润覆盖倍数",
            },
            "avg_distributable_profit_wan": avg_dp,
            "annual_interest_wan": interest,
            "coverage_multiple": multiple,
            "threshold": COVERAGE_THRESHOLD,
            "meets_threshold": (multiple is not None and multiple >= COVERAGE_THRESHOLD),
            "note": note,
        },
        "yearly": yearly,
        "identity_checks": compute_identity_checks(financials),
    }


def write_results_json(result, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


def write_working_paper_csv(result, path):
    """财务计算底稿 CSV：原始输入、公式、代入值、结果、年份、单位、备注，便于人工复核。"""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["区块", "年份", "项目", "公式", "代入值/原始输入", "结果(展示值)", "单位", "备注"])
        for block in result["yearly"]:
            for k, raw in block["raw_inputs"].items():
                w.writerow(["原始输入", block["year"], raw["label"], "-", raw["value_wan"],
                            fmt(raw["value_wan"]), "万元",
                            "可分配利润口径：" + result["meta"]["distributable_profit_basis"]
                            if k == "distributable_profit" else ""])
            for ind in block["indicators"]:
                w.writerow(["财务指标", block["year"], ind["label"], ind["formula"],
                            ind["substitution"], ind["display"], ind["unit"], ind["note"]])
        cov = result["coverage"]
        bond = result["bond"]
        dp_values = [str(b["raw_inputs"]["distributable_profit"]["value_wan"]) for b in result["yearly"]]
        w.writerow(["覆盖倍数测算", "-", "最近三年平均可分配利润",
                    "三年可分配利润之和/3", "(" + "+".join(dp_values) + ")/3",
                    fmt(cov["avg_distributable_profit_wan"]), "万元", ""])
        w.writerow(["覆盖倍数测算", "-", "债券一年利息",
                    "发行总额(面值)×票面利率÷100（利率按百分数输入）",
                    f"{bond['face_value_total_wan']}×{bond['coupon_rate_percent']}/100",
                    fmt(cov["annual_interest_wan"]), "万元", ""])
        w.writerow(["覆盖倍数测算", "-", "可分配利润覆盖倍数",
                    "平均可分配利润/债券一年利息",
                    f"{cov['avg_distributable_profit_wan']}/{cov['annual_interest_wan']}",
                    fmt(cov["coverage_multiple"]), "倍",
                    f"门槛≥{cov['threshold']}（面向专业投资者公开发行）" + ("；" + cov["note"] if cov["note"] else "")])
        for chk in result["identity_checks"]:
            w.writerow(["勾稽校验", chk["year"], "资产=负债+净资产", "资产总额-负债总额-净资产",
                        f"{chk['left']} vs {chk['right']}", "通过" if chk["ok"] else "不通过", "-",
                        f"差异 {fmt(chk['diff_wan'])} 万元"])
