---
name: bond-financial-calc
description: BondCheck AI 财务计算底稿解读规范：单位口径、全精度与展示值规则、覆盖倍数含义、增长率保护情形。财务分析员/报告撰写员/独立审核员在开始数字工作前必须加载。
type: prompt
whenToUse: 需要读取、引用或核对 outputs/<run_id>/calc/ 下计算底稿（calc_results.json / working_paper.csv）时
---

# 财务计算底稿解读规范

## 文件

- `outputs/<run_id>/calc/calc_results.json`：机器可读结果（全精度数值 + 展示字符串）。
- `outputs/<run_id>/calc/working_paper.csv`：人工复核底稿（Excel 可直接打开，utf-8-sig）。

## 口径与单位（引用数字时必须连同单位）

- 金额：统一**万元**（face_value_total_wan、annual_interest_wan、avg_distributable_profit_wan 等）。
- 比例/利率：**%**（如 debt_ratio、coupon_rate_percent；利率输入为百分数，计算时 ÷100）。
- 比率/倍数：**倍**（current_ratio、quick_ratio、coverage_multiple）。
- 每个指标对象含 `value`（全精度）与 `display`（两位小数字符串）。**对外引用一律用 display 值**，不得自行四舍五入。

## 关键指标口径

- 债券一年利息 = 发行总额(面值) × 票面利率 ÷ 100。
- 可分配利润覆盖倍数 = 最近三年平均可分配利润 ÷ 债券一年利息；门槛 ≥ 1.0（面向专业投资者公开发行，以知识库核验条文为准）。
- 增长率指标 `value` 已为百分数（如 9.09 表示 9.09%）；`note` 非空时（"不适用"等）必须原样引用，不得补算。

## 增长率保护情形（不得输出误导性数字）

- 上年为 0 → 增长率"不适用"；
- 上年为负、本年非负（扭亏为盈）→ "不适用"；
- 两年均为负 → 按上年绝对值计算，正值=亏损收窄；
- 分母为 0 或净资产非正时，对应比率/ROE 为"不适用"。

## 纪律

数字只能来自底稿；禁止手算、估算、编造；发现底稿与报告不一致时以底稿为准并指出差异。
