# BondCheck AI — 基于多智能体协作的企业债券发行可行性智能评估平台

> "AI Coding in Finance" 课程期末个人作业项目

**重要声明**：本系统输出为**发债可行性初步筛查意见**，不构成法律意见、投资建议或对发行条件最终完备性的确认；所有数值仅由 Python 计算，Agent 只做解读。

## 学生信息（公开仓库仅保留占位符，提交前本地填写）

- 姓名 / 学号：【提交前填写，勿提交真实信息至公开仓库】
- 课程：AI Coding in Finance（期末个人作业）
- GitHub 仓库：https://github.com/chenxinyuan09/bondcheck-ai

## 1. 项目背景与业务目标

**目标客户**：券商债券承销部门与企业融资部门。

**客户收到的产品**：发债可行性**初步筛查意见报告**（`report/03_draft_report.md`），附 Python 财务计算底稿（含公式与代入值）、监管核查清单（逐项 pass/fail/unknown+依据与出处）、独立审核结论、运行记录与终态文件（`FINAL_STATUS.md`，三种判断分列）。

**客户使用方式**（四步，详见 docs/data_format.md 与第 7 节命令）：
1. 按模板准备两个 JSON：企业三年财务数据+监管证明信息、拟发行债券参数；
2. 运行 `python3 scripts/run_case.py <企业文件> <债券文件>`（消耗本机会员额度）；
3. 在两道人工审批点（开始确认、交付批准）逐一确认——**审批权限保留给人，系统不自动批准**；
4. 交付后读取 `outputs/<run_id>/` 中报告与清单，unknown 项按待核实清单补充证据后重跑。

立项初筛回答"这家企业现在发债初步看行不行"，不替代审计、法律尽调与注册申报程序。

## 2. 适用范围与边界

- **仅限**：中国境内**一般工商企业**、**面向专业投资者**、**公开发行普通公司债券**。
- **不含**：ABS、可转债/可交换债、非公开发行公司债券；不含城投及房地产专项规则。
- 覆盖倍数门槛为 1.0 倍（《证券法》第十五条"足以支付"）；《公司债券发行与交易管理办法》（证监会令第222号）第十六条的 1.5 倍为面向普通投资者的更高标准，不在本项目范围。
- 法规时效以知识库核验日期（2026-12-19）为限，更新须走审批流程（见 `knowledge/sources.md`）。

## 3. 系统架构

```
data/（JSON输入）                人工审批（2道闸门）
     │                                │
     ▼                                ▼
┌──────────────────────────────────────────────────────┐
│  src/runner.py 运行控制器（状态机/断点恢复/完整性保护） │
│   calc: validator+finance_calc.py（唯一计算来源）       │
│   → analyze  →  check  →  write  →  review ↺≤3轮      │
│     Agent①      Agent②     Agent③     Agent④         │
└──────────────────────────────────────────────────────┘
     │知识库 knowledge/（运行期只读，2026-12-19官方核验）
     ▼
质控层：evidence_check（结构/数字核对）→ 闸门2 → sensitive_scan 脱敏 → DELIVERED
```

- **控制层** `src/runner.py`：状态机、subprocess 真实调用 CLI（`kimi -p --agent=<名>`，仅本机会员额度，无付费 API）、两道人工作业审批、最多三轮审核返工、FAILED/PAUSED 终态、断点恢复。
- **计算层** `src/finance_calc.py` + `src/validator.py`：财务指标、债券利息、覆盖倍数（全精度计算、展示两位小数、增长率保护）；输入校验（科目符号/年份连续/勾稽容差 0.01 万元）。
- **知识库层** `knowledge/regulations.json` v1.0.0：《证券法》（2019修订）+《公司债券发行与交易管理办法》（证监会令第222号），15 条含类别/阈值/原文/出处/核验日期。
- **Agent 层**：四个 `.kimi-code/agents/` 真实 Kimi Code Agent（下表）。
- **质控层**：`src/evidence_check.py`（必备章节/VERDICT 解析/报告数字引用核对）、`src/sensitive_scan.py`（交付前脱敏）。

## 4. 四个 Agent 职责（详见 AGENTS.md 契约）

| Agent | 步骤 | 职责 | 输入 → 输出 | 工具 |
|---|---|---|---|---|
| 财务分析员 `bond-financial-analyst` | analyze | 解读底稿，分析财务状况与风险（不得手算数字） | 企业数据+calc 底稿 → `analysis/01_financial_analysis.md` | Read/Grep/Glob/Write |
| 监管研究员 `bond-regulatory-researcher` | check | 依据知识库逐项 pass/fail/unknown（unknown≠通过） | 证据字段+知识库 → `checks/02_regulatory_checklist.md`+`02_checks.json` | 上述+WebSearch/FetchURL（仅核验证规） |
| 报告撰写员 `bond-report-writer` | write（含返工） | 整合底稿/分析/清单，逐字引用展示值撰写报告 | 全部前序产物 → `report/03_draft_report.md` | Read/Grep/Glob/Write |
| 独立审核员 `bond-independent-reviewer` | review | 质量关卡：数字/结论/结构/风险揭示核对，输出 VERDICT | 报告+全部底层文件（只读） → `review/04_review_roundN.md` | Read/Grep/Glob/Write |

四 Agent 统一：`subagents: []`、无 Bash/Edit、产物中文 Markdown；运行期输入/知识库/已完成产物只读锁定 + SHA256 防篡改（阶段5加固，含审核员不得覆盖被审报告）。

## 5. 项目级 Skills（真实可发现，Agent 实际加载）

| Skill | 内容 | 使用方 |
|---|---|---|
| `bond-financial-calc` | 底稿口径/单位/展示值规则/增长率保护 | 分析员、撰写员、审核员 |
| `bond-regulatory-kb` | 知识库版本与引用纪律、unknown 红线、阈值白名单 | 研究员、审核员 |

证据：案例A原始 CLI 日志（stream-json tool_calls）显示四 Agent 共 6 次实际读取 SKILL.md（见 docs/phase7_record.md 第5节）。

## 6. 工作流程

详见 **[docs/workflow.md](docs/workflow.md)**（Mermaid + ASCII，与 runner.py 逐节点一致）。简图：

```
闸门1(人工确认) → calc(Python) → Agent① → Agent② → Agent③ ⇄ Agent④(≤3轮)
      ↓拒绝/CLI失败/产物缺失/完整性破坏=PAUSED；第3轮REVISE=FAILED(不得交付)
PASS → Python重算比对 → 闸门2(人工批准) → 脱敏扫描 → DELIVERED
每步完成即写 state.json，中断后重跑自动断点续跑（已完成 Agent 不重复调用）
```

## 7. 环境配置与运行命令

要求：Python 3.8+（纯标准库，零依赖，无需 pip install）；本机已登录 Kimi Code CLI（调用消耗本机会员额度，不使用任何额外付费 API）。

```bash
# 1) 运行全部测试（不消耗额度）
python3 -m unittest discover tests -v

# 2) 通用案例真实运行（消耗额度；两道人工审批须在 gate_approval.txt 写 yes/no 后重跑续跑）
python3 scripts/run_case.py huaming_steel.json huaming_bond.json                     # 案例A
python3 scripts/run_case.py huaming_steel_missing_evidence.json huaming_bond.json   # 案例A2
python3 scripts/run_case.py hongyuan_textile.json hongyuan_bond.json                # 案例B
python3 scripts/run_case_a.py                                                       # 案例A专用驱动（等价）

# 3) 交互式菜单（选择企业与债券，同样两道人工审批）
python3 src/runner.py

# 4) 审核员把关演示（T4：fixture 已明确标注注入错数，1 次真实审核员调用）
python3 scripts/t4_reviewer_fixture.py

# 5) 脱敏扫描自查
python3 src/sensitive_scan.py .
```

## 8. 目录结构与输出文件

```
bondcheck-ai/
├── task.md / AGENTS.md          # 开发计划 / 四 Agent 工作契约
├── data/                        # 输入（全部为明确标注的虚构模拟数据）
│   ├── companies/               # 企业文件：三年财务+三项监管证明信息
│   └── bonds/                   # 债券文件：发行总额/票面利率/期限/用途
├── knowledge/                   # 监管知识库 v1.0.0（运行期只读）
│   ├── regulations.json / sources.md（官方核验记录）/ CHANGELOG.md
├── src/                         # validator / finance_calc / runner / evidence_check / sensitive_scan
├── .kimi-code/agents/ skills/   # 四 Agent 定义 / 两个项目级 Skills
├── prompts/                     # 四步骤任务提示词模板
├── scripts/                     # run_case_a.py / run_case.py / t4_reviewer_fixture.py
├── tests/                       # 118 项单元/控制器/知识库/驱动测试（mock 与真实严格区分）
├── docs/                        # workflow.md / data_format.md / phase1-8 记录 / regression/
└── outputs/<run_id>/            # 每次运行产物（logs_raw/ 不入库）
```

单次运行产物：`calc/`（底稿 JSON+CSV）→ `analysis/` → `checks/` → `report/` → `review/` → `evidence/`（每步真实调用证据：session_id/耗时/退出码/校验结果）→ `FINAL_STATUS.md`（终态，三种判断分列）+ `state.json`/`run_log.jsonl`；原始 CLI 日志仅留本地 `logs_raw/`（.gitignore 排除）。

## 9. 三个模拟案例结果对照（企业数据为虚构模拟；AI 调用/财务计算/审核/交付均为真实运行）

| 案例 | 真实运行 | 覆盖倍数（Python） | 质量审核（审核员） | 综合发行条件判断（清单法定门槛） | 交付 |
|---|---|---|---|---|---|
| A 华明钢铁 | run-20261219-201709 | 7.67 倍 → 满足 | 第1轮 PASS | **通过**（0 fail / 0 unknown，以知识库覆盖为限；程序与材料 2 项 unknown 不阻断） | DELIVERED |
| A2 华明·证明缺失 | run-20261220-005532 | 7.67 倍 → 满足 | 第1轮 PASS | **待核实**（法定门槛 5 项 unknown——关键条件未核实，不得表述为满足发行条件） | DELIVERED（含一次真实 CLI 失败与断点恢复） |
| B 宏远纺织 | run-20261220-004402 | 0.45 倍 → 不满足 | 第1轮 PASS | **未通过初筛**（fail 1：覆盖倍数；unknown 4） | DELIVERED |

**三种判断严格区分**（要求3）：
1. **质量审核**（审核员）：报告质量——数字是否引用底稿、结论是否如实、结构是否完整。风险案例 B 的报告如实揭示风险，质量 PASS 且照常交付；**质量 PASS ≠ 发行条件满足**。
2. **财务指标判断**（Python）：覆盖倍数等仅回答"数值条件"，负债率/流动比率/现金流仅作风险分析（statutory=false），均不构成法定门槛。
3. **综合发行条件判断**（监管清单）：法定发行条件+禁止情形逐项 pass/fail/unknown——**fail→未通过初筛；unknown→待核实（不得表述为满足）**；A2 的 FINAL_STATUS.md 明确显示"待核实（法定门槛 unknown 5 项）"。

各案例证据：`outputs/<run_id>/`（evidence、run_log、FINAL_STATUS）+ 独立复核记录在 `docs/phase6_record.md`、`docs/phase7_record.md`。

## 10. 测试与证据汇总（118 项全过；严格三分区，不夸大）

| 分区 | 内容 | 数量 | 位置 |
|---|---|---|---|
| 单元测试 | 输入校验 33、财务计算 20、证据校验 11、脱敏扫描 5、知识库 13 | 82 | tests/ |
| 控制器/驱动测试（**mock，明确标注**） | 状态机/返工上限/失败诚实/断点恢复/防篡改/闸门审批/断点匹配（企业+债券双键） | 26 | test_runner_control.py 18、test_run_driver.py 5、test_run_case_generic.py 3 |
| Agent 配置接口测试 | 四 Agent 可发现/frontmatter/工具白名单 | 10 | test_agents_config.py |
| **真实运行（真实 Agent 调用，session_id 留痕）** | 正式交付 3 个案例（A/B/A2）各 4 次成功调用共 12 次；A2 另有 2 次写步失败尝试（exit=1，见 run_log）；T4 为独立真实审核演示 1 次 | 12 次成功（3 交付）+ 1 次演示 + 2 次失败尝试 | outputs/ 各 run 目录 |
| **故意注入错误的演示（明确标注）** | T4 错数 fixture（7.67→12.00）→ 真实审核员 REVISE | 1 | outputs/t4_reviewer_fixture_20261220/、docs/regression/t4_reviewer_gate.md |
| **mock 演示（明确标注）** | 返工上限/断点恢复语义 | 2 | docs/regression/rework_cap_mock_demo.txt |

各阶段真实记录：`docs/phase1_record.md` ~ `docs/phase8_record.md`；演练归档：`docs/regression/`。

## 11. 项目局限性（如实说明，不夸大能力）

1. **法规时效性**：知识库核验于 2026-12-19；法规修订后须走"提案→官方核验→回归→人工批准→版本+1"流程，否则结论可能过时。
2. **资料完整性依赖**：非财务监管证据（治理、违约、募资用途）以企业自报+证明字段为准；缺失时一律 unknown（A2 演示），系统不能替代审计报告、征信报告与律师核查。
3. **AI 输出不确定性**：Agent 结论存在模型固有不稳定性（如案例B中研究员对募资用途采取更保守的 unknown 判定）；系统以 Python 数值判定+知识库纪律+独立审核+人工审批约束，但不能完全消除。
4. **初步筛查意见**：报告不构成法律意见或投资建议；注册制程序、申报材料齐备性等属承销机构后续工作。
5. **模拟数据**：全部企业与债券均为课程作业虚构模拟，不指向任何真实主体；真实业务使用前须以审计数据重跑并人工复核。

## 12. 质量验收标准与人工保留的权限

**质量验收标准**（交付须同时满足）：
1. 独立审核员在**最多 3 轮内**出具 `VERDICT: PASS`（第 3 轮仍 REVISE 则 FAILED 拒交付）；
2. 报告中每个关键数字与 Python 底稿展示值一致（evidence_check 引用核对 + 审核员逐数字复核）；
3. 监管核查逐项给出 pass/fail/unknown 且附法规依据与官方出处；**unknown 不得表述为通过**；
4. 运行完整性校验 0 问题（输入/知识库/产物哈希一致，无篡改、无缺失）；
5. 交付前脱敏扫描 0 命中；原始 CLI 日志不入库；
6. 回归测试 118 项全过。

**保留给人（平台所有方/使用者）的判断与审批权限——系统不自动替代**：
1. **闸门1 确认开始**：运行前人工确认输入数据并批准锁定；
2. **闸门2 批准交付**：质量 PASS 后由人决定是否交付（即使发行条件不满足，如实揭示的报告也可被人驳回）；
3. **知识库更新批准**：法规更新须"提案→官方核验→回归测试→人工批准→版本+1"；
4. **发行条件最终认定**：保留给有权机关、发行人律师与承销机构；AI 输出仅为初步筛查意见；
5. **unknown 项采信**：关键条件待核实事项须经人工补充证据后方可采信。

## 13. 公开仓库纪律与验收

- 不提交密钥/凭证/个人敏感信息；原始 CLI 日志仅存本地（.gitignore 排除 `outputs/**/logs_raw/`）；入库前经脱敏扫描（0 命中）。
- 仅本地提交，**不自动 push**；学生姓名/学号保留占位符。
- 逐项验收清单（对照 task.md）：**[docs/acceptance_checklist.md](docs/acceptance_checklist.md)**。

## 当前进度

- [x] 阶段0–7：CLI 验证 / 骨架 / 财务计算与校验 / 模拟案例 / 运行控制器 / 四 Agent / 监管知识库 / 工作流与数据格式 / 案例A、B、A2 真实运行 / T4-T11 演练（见 docs/phase*_record.md）
- [x] 阶段8：README 定稿、断点匹配缺陷修复（债券参数）、终态综合判断增强（docs/phase8_record.md）
- [ ] 提交前：本地填写学生信息；按课程要求打包/推送（由本人决定，系统永不自动 push）
