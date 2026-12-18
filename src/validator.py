"""输入数据校验：完整性、年份对应、科目符号合法性、勾稽关系。

金额单位统一为万元（currency_unit 必须为"万元"）。
所有校验问题以结构化列表返回，不抛异常中断；runner 据此拒绝启动并给出全部错误。
"""

import json

CURRENCY_UNIT = "万元"

ABS_TOLERANCE_WAN = 0.01  # 勾稽关系绝对容差（万元），容忍四舍五入误差

# 科目字典：label=中文名，sign=符号规则
#   positive      必须 > 0
#   nonnegative   必须 >= 0
#   allow_negative 允许为负（净利润、现金流等）
SUBJECTS = {
    "total_assets": {"label": "资产总额", "sign": "positive"},
    "total_liabilities": {"label": "负债总额", "sign": "nonnegative"},
    "net_assets": {"label": "所有者权益（净资产）", "sign": "allow_negative"},
    "current_assets": {"label": "流动资产", "sign": "positive"},
    "current_liabilities": {"label": "流动负债", "sign": "nonnegative"},
    "inventory": {"label": "存货", "sign": "nonnegative"},
    "operating_revenue": {"label": "营业收入", "sign": "positive"},
    "operating_cost": {"label": "营业成本", "sign": "nonnegative"},
    "net_profit": {"label": "净利润", "sign": "allow_negative"},
    "distributable_profit": {"label": "可分配利润", "sign": "allow_negative"},
    "operating_cash_flow": {"label": "经营活动现金流量净额", "sign": "allow_negative"},
}

_SIGN_MESSAGES = {
    "positive": "{label}必须为正数（实际值：{value}）",
    "nonnegative": "{label}不能为负（实际值：{value}）",
    "allow_negative": "",
}


def _err(where, message):
    return {"where": where, "message": message}


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_sign(field, value, where):
    rule = SUBJECTS[field]["sign"]
    label = SUBJECTS[field]["label"]
    ok = {
        "positive": value > 0,
        "nonnegative": value >= 0,
        "allow_negative": True,
    }[rule]
    if not ok:
        return _err(where, _SIGN_MESSAGES[rule].format(label=label, value=value))
    return None


def validate_company(data):
    """校验企业财务数据，返回错误列表（空列表=通过）。"""
    errors = []
    if not isinstance(data, dict):
        return [_err("company", "企业数据必须是 JSON 对象")]

    for field in ("company_name", "currency_unit", "financials", "distributable_profit_basis"):
        if field not in data:
            errors.append(_err(field, f"缺少必填字段：{field}"))
    if errors:
        return errors

    if not isinstance(data["company_name"], str) or not data["company_name"].strip():
        errors.append(_err("company_name", "企业名称必须是非空字符串"))
    if data["currency_unit"] != CURRENCY_UNIT:
        errors.append(_err("currency_unit", f'金额单位必须是"{CURRENCY_UNIT}"（实际：{data["currency_unit"]}）'))
    if not isinstance(data["distributable_profit_basis"], str) or not data["distributable_profit_basis"].strip():
        errors.append(_err("distributable_profit_basis", "必须注明可分配利润口径（如合并报表口径），且不得与净利润混用"))

    financials = data["financials"]
    if not isinstance(financials, list):
        errors.append(_err("financials", "financials 必须是数组（每年一条记录）"))
        return errors
    if len(financials) != 3:
        errors.append(_err("financials", f"必须提供最近三年数据（实际 {len(financials)} 年）"))
        return errors

    years = []
    for record in financials:
        if not isinstance(record, dict):
            errors.append(_err("financials", "每年的财务数据必须是对象"))
            continue
        year = record.get("year")
        if isinstance(year, bool) or not isinstance(year, int):
            errors.append(_err("financials.year", f"year 必须是整数年份（实际：{year!r}）"))
            continue
        years.append(year)
        where = f"{year}年"
        for field in SUBJECTS:
            if field not in record:
                errors.append(_err(f"{where}:{field}", f"缺少财务科目：{SUBJECTS[field]['label']}（{field}）"))
                continue
            value = record[field]
            if not _is_number(value):
                errors.append(_err(f"{where}:{field}", f"{SUBJECTS[field]['label']}必须是数字（实际：{value!r}）"))
                continue
            sign_error = _check_sign(field, value, f"{where}:{field}")
            if sign_error:
                errors.append(sign_error)

    if len(years) == 3:
        if len(set(years)) != 3:
            errors.append(_err("financials", f"年份重复：{sorted(years)}，三年数据不得重复"))
        else:
            ordered = sorted(years)
            if ordered[2] - ordered[0] != 2:
                errors.append(_err("financials", f"年份必须连续覆盖最近三年（实际：{ordered}）"))
        errors.extend(_cross_checks(financials))
    return errors


def _cross_checks(financials):
    """科目间勾稽与逻辑关系：资产=负债+净资产；流动/存货子集关系。"""
    errors = []
    for record in financials:
        year = record.get("year", "?")
        where = f"{year}年"
        missing = [f for f in ("total_assets", "total_liabilities", "net_assets",
                               "current_assets", "current_liabilities", "inventory") if f not in record]
        if missing:
            continue
        ta, tl, na = record["total_assets"], record["total_liabilities"], record["net_assets"]
        ca, cl, inv = record["current_assets"], record["current_liabilities"], record["inventory"]
        if _is_number(ta) and _is_number(tl) and _is_number(na):
            diff = abs(ta - tl - na)
            if diff > ABS_TOLERANCE_WAN:
                errors.append(_err(
                    f"{where}:勾稽关系",
                    f"资产总额({ta}) ≠ 负债总额({tl}) + 净资产({na})，差异 {diff} 万元，超出容差 {ABS_TOLERANCE_WAN} 万元"))
        pairs = [(ca, ta, "流动资产", "资产总额"), (cl, tl, "流动负债", "负债总额"), (inv, ca, "存货", "流动资产")]
        for sub, total, sub_label, total_label in pairs:
            if _is_number(sub) and _is_number(total) and sub > total:
                errors.append(_err(f"{where}:勾稽关系", f"{sub_label}({sub})不应大于{total_label}({total})"))
    return errors


def validate_bond(data):
    """校验拟发行债券参数，返回错误列表（空列表=通过）。"""
    errors = []
    if not isinstance(data, dict):
        return [_err("bond", "债券参数必须是 JSON 对象")]

    name = data.get("bond_name")
    if not isinstance(name, str) or not name.strip():
        errors.append(_err("bond_name", "债券名称必须是非空字符串"))

    face = data.get("face_value_total")
    if not _is_number(face) or face <= 0:
        errors.append(_err("face_value_total", f"发行总额（面值）必须是正数，单位万元（实际：{face!r}）"))

    rate = data.get("coupon_rate_percent")
    if not _is_number(rate) or not 0 < rate < 100:
        errors.append(_err("coupon_rate_percent", f"票面利率必须是 0 到 100 之间的数字，单位 %%（实际：{rate!r}）"))

    term = data.get("term_years")
    if isinstance(term, bool) or not isinstance(term, int) or not 1 <= term <= 50:
        errors.append(_err("term_years", f"期限必须是 1 到 50 之间的整数年（实际：{term!r}）"))

    proceeds = data.get("use_of_proceeds")
    if not isinstance(proceeds, str) or not proceeds.strip():
        errors.append(_err("use_of_proceeds", "必须填写募集资金用途（供募集资金用途合规筛查使用）"))
    return errors


def load_json_file(path):
    """读取并解析 JSON 文件，返回 (data, errors)。"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f), []
    except json.JSONDecodeError as e:
        return None, [_err(str(path), f"JSON 解析失败（第{e.lineno}行第{e.colno}列）：{e.msg}")]
    except OSError as e:
        return None, [_err(str(path), f"文件读取失败：{e}")]


def format_errors(errors):
    lines = [f"  - [{e['where']}] {e['message']}" for e in errors]
    return "\n".join(lines)
