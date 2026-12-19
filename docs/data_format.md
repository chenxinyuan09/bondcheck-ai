# 输入数据格式说明（照模板填数即可）

本文件面向**零编程基础**的使用者：不需要会写代码，只要用记事本/文本编辑器
照葫芦画瓢地改数字即可。系统全部输入只有两个 JSON 文件：一个"企业文件" +
一个"债券文件"。

## 0. 编辑注意事项（先读这个）

1. 用**文本编辑器**（Windows 记事本、macOS 文本编辑、VS Code 均可）打开 JSON 文件，
   不要用 Word（会带入隐藏格式）。
2. JSON 格式铁律：**英文标点**——引号 `"`、冒号 `:`、逗号 `,`；数字不要加千分位逗号
   （写 `150000`，不要写 `150,000`）；最后一行后面**不要**多写逗号。
3. 改完保存后，运行 `python3 src/runner.py` 时第一步会自动校验：
   缺字段、非法数值、三年不连续、资产≠负债+净资产等都会用中文报错并指出位置。

## 1. 企业文件：`data/companies/<企业名>.json`

复制现有模板（如 `huaming_steel.json`）改名后改数字即可。完整字段说明：

### 1.1 基本信息

| 字段 | 填什么 | 例子 |
|---|---|---|
| `company_name` | 企业全称 | `"某某制造有限公司【虚构模拟】"` |
| `data_note` | 数据说明（真实业务填"真实数据"，测试填"虚构模拟"） | 照抄模板 |
| `currency_unit` | 金额单位（固定） | `"万元"` |
| `distributable_profit_basis` | 可分配利润口径说明 | 照抄模板 |
| `company_nature` | 企业性质（有限公司/股份公司、上市与否等） | `"有限责任公司（非上市）"` |

### 1.2 监管证明信息（三项，逐项照填）

| 字段 | 子字段 | 填什么 |
|---|---|---|
| `org_status`（组织机构） | `description` | 一句话陈述治理运行情况 |
| | `evidence_provided` | 有证明填 `true`，没有填 `false` |
| | `evidence_note` | 证明材料名称（如"公司章程、三会决议"） |
| `existing_defaults`（存续违约） | `status` | 无违约 `"none"`；有且仍在继续 `"continuing"`；无法核实 `"unknown"` |
| | `description` / `evidence_provided` / `evidence_note` | 同上 |
| `historical_proceeds_changes`（历史募资用途变更） | `has_changes` | 无 `false`；有 `true`；无法核实 `"unknown"` |
| | `description` / `evidence_provided` / `evidence_note` | 同上 |

> 纪律：**证明材料缺失就老实填 `false` / `"unknown"`**。系统会把对应核查项标为
> "待核实（unknown）"，绝不会当作通过——这是设计要求，不是报错。

### 1.3 三年财务数据 `financials`（最重要）

- 固定填**最近三年**、每年一条、`year` 连续不重复（如 2023、2024、2025）。
- **金额单位一律为万元**；比率类字段不用填（系统自动算）。
- `net_profit`（净利润）与 `distributable_profit`（可分配利润）是**两个独立字段**，
  不能互相替代；两者都可以为负（亏损就填负数）。
- `operating_cash_flow`（经营活动现金流量净额）**允许为负**。
- 每条含 12 个科目：

| 科目 | 含义 | 可否为负 |
|---|---|---|
| `year` | 年份（整数） | — |
| `total_assets` | 资产总额 | 否 |
| `total_liabilities` | 负债总额 | 否 |
| `net_assets` | 所有者权益（净资产） | 可以（资不抵债时） |
| `current_assets` / `current_liabilities` | 流动资产 / 流动负债 | 否 |
| `inventory` | 存货 | 否 |
| `operating_revenue` | 营业收入 | 否（为 0 时比率自动标"不适用"） |
| `operating_cost` | 营业成本 | 否 |
| `net_profit` | 净利润 | **可以** |
| `distributable_profit` | 可分配利润 | **可以** |
| `operating_cash_flow` | 经营活动现金流量净额 | **可以** |

勾稽校验：系统逐年检查 `资产总额 − 负债总额 − 净资产 ≈ 0`（容差 0.01 万元），
不满足会报错并指明年份。

### 1.4 填数示例（一年）

```json
{"year": 2025, "total_assets": 1020000, "total_liabilities": 530400, "net_assets": 489600,
 "current_assets": 510000, "current_liabilities": 330000, "inventory": 200000,
 "operating_revenue": 860000, "operating_cost": 705600,
 "net_profit": 62000, "distributable_profit": 56000, "operating_cash_flow": 98000}
```

## 2. 债券文件：`data/bonds/<债券名>.json`

| 字段 | 填什么 | 注意 |
|---|---|---|
| `bond_name` | 债券全称 | 标明"面向专业投资者公开发行公司债券" |
| `data_note` | 说明文字 | 照抄模板 |
| `face_value_total` | 发行总额（面值），**万元** | 如 15 亿元填 `150000` |
| `coupon_rate_percent` | 票面利率，**百分数** | 4.2% 填 `4.2`（系统计算时自动 ÷100） |
| `term_years` | 期限（年，整数） | 如 `5` |
| `use_of_proceeds` | 募集资金用途 | 如"偿还银行借款及补充流动资金"；**含"弥补亏损"会被判不满足发行条件**（证券法第十五条第二款） |

## 3. 输入底稿与单位口径（核对用）

- 全部金额：**万元**；比例/利率：**%**（百分数输入，计算时 ÷100）；比率/倍数：**倍**。
- 计算过程保留完整精度，展示结果保留两位小数；底稿 `working_paper.csv` 含
  原始输入、公式、代入值、结果、年份、单位，便于人工复核。
- 增长率保护：上年为 0 或扭亏为盈时，系统输出"不适用"并说明，不会给出误导性百分比。
