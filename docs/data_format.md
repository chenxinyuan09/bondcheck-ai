# 输入数据格式说明（data/）

所有金额单位为**万元**；比例/利率按**百分数**输入（如 4.2 表示 4.2%，计算时除以 100）；年份必须为覆盖最近三年的 3 个连续整数年份。所有数据须先通过 `src/validator.py` 校验，再交给 `src/finance_calc.py` 计算。

## 一、企业财务数据：`data/companies/<企业>.json`

```json
{
  "company_name": "企业全称【必须标注虚构模拟，不指向真实主体】",
  "data_note": "数据来源与虚构声明",
  "currency_unit": "万元",
  "distributable_profit_basis": "可分配利润口径说明（必填，如合并报表口径）",
  "company_nature": "企业性质（组织形式、上市状态、所有制）",
  "org_status":              { "description": "组织机构运行情况陈述", "evidence_provided": true/false, "evidence_note": "证明情况说明" },
  "existing_defaults":       { "status": "none/unknown", "description": "存续债务违约情况陈述", "evidence_provided": true/false, "evidence_note": "..." },
  "historical_proceeds_changes": { "has_changes": false/true/"unknown", "description": "历史募集资金用途变更情况", "evidence_provided": true/false, "evidence_note": "..." },
  "financials": [
    { "year": 2023,
      "total_assets": 0, "total_liabilities": 0, "net_assets": 0,
      "current_assets": 0, "current_liabilities": 0, "inventory": 0,
      "operating_revenue": 0, "operating_cost": 0,
      "net_profit": 0, "distributable_profit": 0, "operating_cash_flow": 0 },
    { "year": 2024, "...": "..." },
    { "year": 2025, "...": "..." }
  ]
}
```

### 必填财务科目与符号规则（validator.SUBJECTS）

| 字段 | 含义 | 符号规则 |
|---|---|---|
| total_assets | 资产总额 | 必须 > 0 |
| total_liabilities | 负债总额 | 必须 ≥ 0 |
| net_assets | 所有者权益（净资产） | 允许为负（资不抵债是有效风险信号） |
| current_assets | 流动资产 | 必须 > 0 |
| current_liabilities | 流动负债 | 必须 ≥ 0（为 0 时比率类指标输出"不适用"） |
| inventory | 存货 | 必须 ≥ 0，且 ≤ 流动资产 |
| operating_revenue | 营业收入 | 必须 > 0 |
| operating_cost | 营业成本 | 必须 ≥ 0 |
| net_profit | 净利润 | **允许为负**；与可分配利润相互独立，不得替代 |
| distributable_profit | 可分配利润 | **允许为负**；独立必填字段，须填写口径说明 |
| operating_cash_flow | 经营活动现金流量净额 | **允许为负** |

### 校验规则摘要

1. `financials` 必须恰好 3 条；年份不得重复、必须连续（如 2023/2024/2025）；`year` 必须是整数。
2. 所有金额必须为数字（字符串、布尔值报错）；金额单位为万元。
3. 勾稽关系：资产总额 = 负债总额 + 净资产（容差 0.01 万元）；流动资产 ≤ 资产总额；流动负债 ≤ 负债总额；存货 ≤ 流动资产。
4. 错误按 `年份:科目` 定位，一次报告全部问题。

## 二、拟发行债券参数：`data/bonds/<债券>.json`

```json
{
  "bond_name": "债券全称【标注虚构模拟】",
  "data_note": "虚构声明",
  "face_value_total": 150000,
  "coupon_rate_percent": 4.2,
  "term_years": 5,
  "use_of_proceeds": "募集资金用途（必填，供募集资金用途合规筛查）"
}
```

| 字段 | 含义 | 规则 |
|---|---|---|
| face_value_total | 发行总额（面值），万元 | 数字，> 0 |
| coupon_rate_percent | 票面利率（年），**百分数输入** | 数字，0 < r < 100；计算利息时除以 100 |
| term_years | 期限 | 整数，1–50 |
| use_of_proceeds | 募集资金用途 | 非空字符串 |

## 三、监管证明资料的表达（供后续 Agent 核查）

- `org_status` / `existing_defaults` / `historical_proceeds_changes` 三个对象的 `evidence_provided` 字段表达证明是否提供：
  - `true`：Agent 可基于陈述+证明作出核查结论；
  - `false`：**必须标记为 unknown/待核实**，且关键发行条件存在未知项时，不得判定"满足发行条件"（见 task.md 判定纪律）。
- 财务科目缺失属于输入错误，validator 会直接拒绝；非财务监管证据缺失不影响 validator 通过，由核查环节按未知处理——两者性质不同，刻意区分。

## 四、当前示例文件

| 文件 | 案例 |
|---|---|
| data/companies/huaming_steel.json | 案例A：华明钢铁（财务良好，覆盖充足） |
| data/companies/huaming_steel_missing_evidence.json | 案例A2：案例A的财务 + 监管证明资料缺失 |
| data/companies/hongyuan_textile.json | 案例B：宏远纺织（杠杆上升、现金流恶化、覆盖不足） |
| data/bonds/huaming_bond.json | 案例A/A2 拟发行债券 |
| data/bonds/hongyuan_bond.json | 案例B 拟发行债券 |
