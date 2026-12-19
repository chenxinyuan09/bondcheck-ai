---
name: bond-regulatory-kb
description: BondCheck AI 监管知识库使用规范：版本与出处字段、pass/fail/unknown 判定纪律、unknown 不等于通过、引用格式。监管研究员/独立审核员在开始核查工作前必须加载。
type: prompt
whenToUse: 需要依据或核对 knowledge/regulations.json 及 checks 产物中的监管结论时
---

# 监管知识库使用规范

## 文件与结构

- `knowledge/regulations.json`：**客户项目运行期间只读**；含顶层 `version`、`updated_at`、`scope`（业务范围）与 `items[]`。
- 每条 item 字段：`id`（唯一编号）、`category`（法定发行条件/禁止情形/程序要求/申报材料要求/风险关注）、`statutory`（是否法定依据；风险关注类恒为 false，不得作为法定门槛）、`title`（法规名称）、`issuer`（发文机关）、`doc_no`（文号）、`article`（条款）、`quote`（官方文本关键原文）、`summary`（要旨）、`standard`（判断标准：pass/fail/unknown 各情形的界定）、`evidence_required`（所需证明材料清单）、`threshold`（数值阈值，无则 null）、`official_url`（官方来源链接，风险关注类为 null）、`verified_at`（官方渠道核验日期）、`note`（适用说明）。
- **类别纪律**：`法定发行条件` 与 `禁止情形` 是硬性门槛；`程序要求`（如注册制申报程序）与 `申报材料要求`（如证券法第十六条文件清单）是程序/材料提示，标 unknown 不阻断初筛结论；`风险关注` 仅为财务风险分析依据。
- **阈值纪律**：当前带数值阈值的法定条目仅有 SEC-15-2（覆盖倍数 ≥ 1.0，面向专业投资者；由 Python 计算，可分配利润不得以净利润替代）与 CB-222-16（1.5 倍，面向普通投资者的更高标准，非本项目门槛）。资产负债率、流动比率、现金流等无量化法定门槛，对应风险关注类条目 statutory=false。
- 变更记录见 `knowledge/CHANGELOG.md`；知识库更新必须走"提案→官方核验→回归测试→人工批准→版本+1"流程。

## 判定纪律（红线）

1. 每项核查结论只能是 **pass / fail / unknown**：
   - pass：知识库有明确条文 + 发行人事实与证明齐备且符合；
   - fail：知识库有明确条文 + 发行人不满足（如覆盖倍数 < 阈值，数值以 calc_results.json 为准）；
   - unknown：知识库未覆盖、证明缺失、或事实无法核实——**必须**写明证据缺口与待核实事项。
2. **unknown 不等于通过**。关键发行条件存在 unknown 时，整体结论不得表述"满足发行条件"。
3. 知识库文件不存在或条目缺失：相应项一律 unknown 并注明"知识库未覆盖，待核验"，**严禁编造法规名称、文号、条款或 URL**。
4. 不得以一般财务指标代替法律判断；法定条件与风险关注点在清单中分开表述。

## 引用格式（写入产物时）

`《法规名称》（发文机关，文号）第X条：要旨（官方URL，核验日期）`。法律判断的真值以知识库对应版本为准。
