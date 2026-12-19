"""产物完整性与证据校验：结构、必备章节、核查清单 schema、审核结论格式、数字一致性。

控制器依赖本模块做"深度校验"（而非仅检查文件是否存在）：
- 审核结论首行必须是 VERDICT: PASS / VERDICT: REVISE（独立审核员的报告质量结论）；
- 报告必须引用 Python 底稿中的覆盖倍数与一年利息展示值（Agent 不得改数字）；
- checks.json 每项结果只能是 pass/fail/unknown；
- 发行条件的数值判定只信 calc_results.json（Python 计算），并与原始输入重算比对。
"""

import json
import re

from src.finance_calc import fmt


class EvidenceError(Exception):
    pass


VERDICT_RE = re.compile(r"^VERDICT:\s*(PASS|REVISE)\s*$", re.MULTILINE)

REQUIRED_SECTIONS = {
    "analyze": ["## 财务状况分析", "## 风险识别"],
    "check": ["## 核查结论"],
    "write": ["# 发债可行性初步筛查意见", "## 发行条件核查", "## 风险提示"],
}

VALID_CHECK_RESULTS = {"pass", "fail", "unknown"}


def parse_review_verdict(text):
    """解析审核结论。返回 (verdict|None, issues)。"""
    lines = text.splitlines()
    first = lines[0].strip() if lines else ""
    m = re.match(r"^VERDICT:\s*(PASS|REVISE)\s*$", first)
    if not m:
        return None, [f"审核报告首行必须是 'VERDICT: PASS' 或 'VERDICT: REVISE'（实际：{first!r}）"]
    issues = [l.strip() for l in lines[1:] if l.strip().startswith(("问题", "-", "1", "2", "3"))]
    return m.group(1), issues


def check_md_sections(path, sections):
    """检查 Markdown 产物是否包含全部必备章节，返回缺失列表。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return [f"无法读取 {path}: {e}"]
    return [s for s in sections if s not in text]


def check_checks_json(path):
    """校验监管核查清单 checks.json 的 schema。返回 (items, errors)。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return None, [f"checks.json 解析失败：{e}"]
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return None, ["checks.json 必须包含非空的 items 数组"]
    errors = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"items[{i}] 必须是对象")
            continue
        for key in ("id", "item", "result", "basis"):
            if key not in item:
                errors.append(f"items[{i}] 缺少字段 {key}")
        if item.get("result") not in VALID_CHECK_RESULTS:
            errors.append(f"items[{i}].result 必须是 pass/fail/unknown（实际：{item.get('result')!r}）")
    return items, errors


def count_check_results(items):
    counts = {"pass": 0, "fail": 0, "unknown": 0}
    for item in items:
        counts[item["result"]] += 1
    return counts


def report_cites_calc(report_path, calc):
    """报告必须引用底稿展示值：债券一年利息、平均可分配利润、覆盖倍数（展示两位小数）。"""
    try:
        text = report_path.read_text(encoding="utf-8")
    except OSError as e:
        return [f"无法读取报告：{e}"]
    cov = calc["coverage"]
    required = {
        "债券一年利息": fmt(cov["annual_interest_wan"]),
        "最近三年平均可分配利润": fmt(cov["avg_distributable_profit_wan"]),
        "可分配利润覆盖倍数": fmt(cov["coverage_multiple"]),
    }
    missing = [f"报告未引用{k}={v}（底稿展示值，必须一致）" for k, v in required.items() if v not in text]
    return missing


def recompute_coverage(calc_results_path, company, bond):
    """用原始输入重算覆盖倍数，与 calc_results.json 比对（防止产物被篡改）。"""
    try:
        stored = json.loads(calc_results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return [f"calc_results.json 解析失败：{e}"]
    dps = [r["distributable_profit"] for r in company["financials"]]
    interest = bond["face_value_total"] * bond["coupon_rate_percent"] / 100.0
    expected_multiple = (sum(dps) / len(dps)) / interest
    stored_multiple = stored.get("coverage", {}).get("coverage_multiple")
    if stored_multiple is None or abs(stored_multiple - expected_multiple) > 1e-9:
        return [f"calc_results.json 覆盖倍数({stored_multiple}) 与原始输入重算值({expected_multiple}) 不一致"]
    return []
