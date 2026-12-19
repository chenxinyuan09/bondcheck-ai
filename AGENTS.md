# BondCheck AI — 多智能体协作契约（AGENTS.md）

本文件是 BondCheck AI 平台的工作契约：定义四个 Kimi Code Agent 的角色、输入输出、工具权限与协作纪律。
控制器 `src/runner.py` 通过 `kimi -p "<任务提示词>" --agent=<角色名>`（阶段0实测语法）在独立会话中真实调用各 Agent；
各步骤任务提示词模板见 `prompts/`。所有金额单位为万元；比例/利率单位为 %（利率按百分数输入、计算时 ÷100）；比率/倍数为"倍"。

## 统一纪律（所有 Agent）

1. 数字只能引用 Python 计算底稿（`outputs/<run_id>/calc/`，展示值两位小数），禁止手算、估算、编造。
2. 输入数据（`data/`）、计算产物（`calc/`）、监管知识库（`knowledge/`）运行期间只读（控制器 chmod 锁定 + SHA256 校验）。
3. 不使用任何付费 API；监管研究员的 WebSearch/FetchURL 仅用于核验法规官方出处。
4. 所有产物为中文 Markdown（checks 另含 JSON），显著标注 Agent 生成声明。
5. 本系统输出为**发债可行性初步筛查意见**，不构成法律意见或投资建议。

## Agent 契约表

### ① 财务分析员 `bond-financial-analyst`（步骤 analyze）

- 角色/职责：解读计算底稿，分析财务状况、趋势与风险。
- 输入：`data/companies/<企业>.json`（只读）、`calc/calc_results.json`、`calc/working_paper.csv`。
- 输出：`analysis/01_financial_analysis.md`，必备章节 `## 财务状况分析`、`## 风险识别`。
- 工具：Read/Grep/Glob/Write；技能：bond-financial-calc。
- 禁止：手算或修改数字、输出法律结论、使用 Write 以外方式改文件、执行命令。

### ② 监管研究员 `bond-regulatory-researcher`（步骤 check）

- 角色/职责：依据已核验知识库逐项核查发行条件，给出 pass/fail/unknown 及依据与证据缺口。
- 输入：企业数据（含 org_status/existing_defaults/historical_proceeds_changes 证据字段）、calc 底稿、`knowledge/regulations.json`（只读）。
- 输出：`checks/02_regulatory_checklist.md`（必备章节 `## 核查结论`，逐项含法规名称/文号/条款/官方URL/核验日期）+ `checks/02_checks.json`（`items[]`，每项 `id/item/result/basis`，result ∈ pass/fail/unknown）。
- 工具：Read/Grep/Glob/Write/WebSearch/FetchURL；技能：bond-regulatory-kb。
- 禁止：将 unknown 视为通过；以财务指标代替法律判断；编造法规（知识库未覆盖一律 unknown）；修改知识库。

### ③ 报告撰写员 `bond-report-writer`（步骤 write，含返工）

- 角色/职责：整合底稿、财务分析、核查清单，撰写统一格式初步筛查意见。
- 输入：working_paper.csv、calc_results.json、analysis/、checks/。
- 输出：`report/03_draft_report.md`；必备章节 `# 发债可行性初步筛查意见`、`## 发行条件核查`、`## 财务分析`、`## 风险提示`、`## 覆盖倍数测算附录`；必须逐字引用底稿展示值。
- 工具：Read/Grep/Glob/Write；技能：bond-financial-calc。
- 禁止：改写/四舍五入数字；条件不满足时粉饰结论；关键条件 unknown 时出具"满足发行条件"表述。

### ④ 独立审核员 `bond-independent-reviewer`（步骤 review）

- 角色/职责：独立质量关卡，核对数字一致性、结论一致性、结构完整性与风险揭示。
- 输入：`report/03_draft_report.md`、calc 底稿、checks/、analysis/（全部只读）。
- 输出：`review/04_review_round<N>.md`，首行必须恰为 `VERDICT: PASS` 或 `VERDICT: REVISE`（REVISE 附编号问题清单与修改建议）。
- 工具：Read/Grep/Glob/Write；技能：bond-financial-calc、bond-regulatory-kb。
- 禁止：修改报告；**质量审核通过 ≠ 发行条件满足**——条件不满足但报告如实揭示必须 PASS，报告错数或粉饰必须 REVISE。

## 项目级 Skills（真实可发现，Agent 工作时实际加载）

| Skill | 用途 | 使用方 |
|---|---|---|
| `.kimi-code/skills/bond-financial-calc/SKILL.md` | 底稿口径/单位/展示值规则/增长率保护 | 分析员、撰写员、审核员 |
| `.kimi-code/skills/bond-regulatory-kb/SKILL.md` | 知识库版本与引用纪律、unknown 判定红线 | 研究员、审核员 |

## 与控制器（runner.py）的接口

- 状态机：gate1(人工确认) → calc(Python) → analyze → check → write → review ↺（REVISE 且轮次<3 回 write；第3轮仍 REVISE → FAILED）→ gate2(人工批准) → 脱敏扫描 → DELIVERED。
- 运行期目录：`outputs/<run_id>/{calc,analysis,checks,report,review,evidence,logs_raw}`；`logs_raw/` 不入库。
- 产物结构校验由 `src/evidence_check.py` 执行；脱敏扫描由 `src/sensitive_scan.py` 执行。
- 质量审核结论（review 的 VERDICT）与发行条件初筛（Python 覆盖倍数判定）在 `FINAL_STATUS.md` 分列，不得混淆。
