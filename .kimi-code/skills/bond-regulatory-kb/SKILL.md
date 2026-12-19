---
name: bond-regulatory-kb
description: BondCheck AI 监管知识库使用规范：版本与出处字段、pass/fail/unknown 判定纪律、unknown 不等于通过、引用格式。监管研究员/独立审核员在开始核查工作前必须加载。
type: prompt
whenToUse: 需要依据或核对 knowledge/regulations.json 及 checks 产物中的监管结论时
---

# 监管知识库使用规范

## 文件与结构

- `knowledge/regulations.json`：**客户项目运行期间只读**；含顶层 `version`、`updated_at` 与 `items[]`。
- 每条 item 字段：`id`、`title`（法规名称）、`issuer`（发文机关）、`doc_no`（文号）、`article`（条款）、`summary`（原文要旨）、`threshold`（数值阈值，无则 null）、`official_url`（官方出处）、`verified_at`（核验日期）、`note`（适用说明）。
- 变更记录见 `knowledge/CHANGELOG.md`；知识库更新必须走"提案→核验→回归→人工批准→版本+1"流程。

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
