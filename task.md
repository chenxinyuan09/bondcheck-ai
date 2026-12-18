# BondCheck AI 开发计划 v3（课程期末作业）

## 本轮修订说明（逐条落实审核意见）

| # | 意见 | 落实方式 |
|---|---|---|
| 1 | runner 自动调用 CLI，手动仅作备用 | 已验证 `kimi -p --agent <name> --output-format stream-json`（v2.10.1 支持，print 模式默认自动批准常规文件操作，退出码 0/1 可判成败）。runner 用 subprocess 自动执行四 Agent，失败/超时重试一次后降级为手动模式；仅使用本机已登录的 CLI，不调用任何付费 API |
| 2 | 原生项目级 Agents/Skills | 采用 `.kimi-code/agents/*.md`（frontmatter：name/description/tools/disallowedTools/subagents，正文为系统提示词）与 `.kimi-code/skills/<name>/SKILL.md`，格式已对照官方文档核验；开发第一阶段做真实调用冒烟测试，证明可发现、可调用 |
| 3 | 知识库以现行法规为准 |  anchor 改为 **《公司债券发行与交易管理办法》（证监会令第222号，2023-10-12 审议通过，2023-10-20 公布施行）**，官方链接已验证可访问：https://www.csrc.gov.cn/csrc/c101953/c7438204/content.shtml ；《证券法》与上交所现行规则由监管研究员 Agent 逐条联网核验，保留文号/版本/官方URL/核验日期；不研究城投及房地产专项规则 |
| 4 | 严格区分口径与法律判断 | 可分配利润为独立输入字段（标注口径），净利润仅为内部风险指标；核查结论只有 pass/fail/unknown，无法核实一律标 unknown 并在报告写"待核实"；报告题名为"发债可行性初步筛查意见（非法律意见）" |
| 5 | 知识库运行期只读 | runner 在运行开始时记录 KB 版本号+SHA256 快照，Agent 提示词声明只读；运行结束校验哈希未变。更新走独立流程：更新提案→核验→回归测试→人工批准→版本号+1 并写 CHANGELOG |
| 6 | 三轮未通过不得交付 | 第 3 轮仍 REVISE → 状态置为 FAILED 并暂停，写明失败原因，只留档不交付；runner 强制：仅 PASS 可进入批准交付环节，人工审批无权将未通过标记为合格 |
| 7 | 新增四类测试 | 增加：资料缺失测试、输入异常测试、真实断点恢复演练（kill 中断后恢复）、规则/代码变更前后回归对比（固定案例输出 diff 留档） |
| 8 | Agent 全要素说明 + 深度校验 | AGENTS.md 与每个 agent 文件 frontmatter 完整说明输入/输出/工具/技能/知识来源/权限（tools 最小化白名单）；控制器校验产物结构（必备章节/字段）、证据（法规引用+URL+KB版本）、数字一致性（报告关键数字==底稿）、运行状态，而非仅查文件存在 |
| 9 | 产物与脱敏 | 报告(.md)、财务计算底稿(**CSV**+JSON)、核查清单(.md+json)、运行记录(jsonl+CLI输出留痕)；runner 内置脱敏扫描（邮箱/手机号/身份证/密钥模式）+ .gitignore 双重保障；公开仓库纪律写入 README |
| 10 | task.md 与 Git 纪律 | 获批后第一个动作：本计划落盘为项目根目录 `task.md` 并提交；分阶段有意义的 commit；**永不自动 push** |

## v3 补充落实（第三轮审核意见）

1. **科目性质化校验**：validator 内置科目符号字典——净利润、经营活动现金流净额、未分配利润等允许负值；资产/负债/收入类必须为正；债券面值>0、票面利率须在 (0, 100%) 区间。合法负值不得误报（T9 已同步更新）。
2. **《证券法》条文归位**：第十五条为发行条件（含第二款募集资金用途：按募集办法所列用途使用、改变用途须经债券持有人会议决议、不得用于弥补亏损和非生产性支出）；第十六条为发行申请文件清单（仅作材料完备性参考）；第十七条为禁止情形。条文归属以中国人大网官方文本核验后入库。**判定纪律：关键发行条件存在 unknown 项时，不得判定企业满足发行条件**，报告只能表述"初步筛查：未发现明确不符合项，存在待核实事项"。
3. **完整性与脱敏分层**：运行开始生成 data/ 与 knowledge/ 的 SHA256 清单（integrity_manifest.json）；controller 对原始输入、KB、已完成产物做完整性比对与结构校验。产物分两层：`evidence/`（脱敏扫描后可公开提交）与 `logs_raw/`（本地原始日志，.gitignore 不入库）。
4. **README 定稿要素**：学生身份信息（仅必要项）、运行方法、依赖（仅 Python 3 标准库）、文件说明、GitHub 仓库地址。
5. **执行节奏**：获批后第一轮仅执行"task.md 落盘 → 阶段0 CLI 冒烟 → 骨架初始化 → Git 提交"，随后**暂停等待确认**；后续阶段逐个 checkpoint，绝不一次性执行全部开发。

## Context（背景与目标）

为金融研究生（编程零基础）的 "AI Coding in Finance" 期末作业搭建 **BondCheck AI**：基于多智能体协作的企业债券发行可行性智能评估平台。范围严格限定为**中国境内一般工商企业、面向专业投资者、公开发行普通公司债券**。

输入：企业最近三年财务数据 + 拟发行债券参数（标准化 JSON/CSV）。输出：财务分析、发行条件核查、风险识别、发债可行性初步筛查意见，以及底稿、核查清单、运行记录。

**技术原则：仅 Python 3 标准库（零依赖、零安装）；四个 Kimi Code Agent 以项目级 `.kimi-code/agents/` 真实定义、由 runner 通过 CLI 真实调用；不开发网页、数据库、PDF 识别、实时行情；不调用付费 API。**

## Approach（总体方案）

- **分层**：确定性工作（计算、校验、流程控制、脱敏扫描）交给 Python；判断性工作（财务解读、法规比对、成文、审核）交给四个 Agent。**所有数字只由 Python 计算**，Agent 只解读底稿，保证可复现。
- **Agent 自动调用**：`src/runner.py` 逐步执行 `kimi -p --agent <角色名> "<任务提示词>" --output-format stream-json`（cwd=项目根，stdout/stderr 留痕到 outputs/<run>/logs/，超时与重试可配）。某步连续失败两次 → 打印手动 Fallback 指引（复制 prompt 到交互式会话执行），状态机不受影响。
- **权限最小化**：四个 agent 的 frontmatter 限定 tools 白名单（如审核员 Read/Grep/Glob/Write、研究员另加 WebSearch/FetchURL，全部禁用 Bash、禁派子代理 `subagents: []`）。
- **运行控制**：`state.json` 断点恢复；审核-返工循环最多 3 轮；两处人工审批闸门；三轮不过 → FAILED 留档；JSONL 运行日志。
- **知识库版本化与只读**：`regulations.json` 含 version/updated_at/items[]，每项含发文机关/文号/条款/原文摘要/数值阈值/适用说明/官方URL/核验日期。客户项目运行期间只读；更新须走独立核验+回归+人工批准流程并写 `knowledge/CHANGELOG.md`。
- **完整性与脱敏分层**：运行开始时对 data/ 与 knowledge/ 生成 SHA256 清单；evidence_check 校验输入完整性（清单比对）、KB 版本哈希、产物结构与必备证据。产物分两层：`evidence/`（脱敏扫描后提交）与 `logs_raw/`（本地原始日志，gitignore 不入库）。

## Key changes（具体设计）

### 1. 文件结构（v2）

```
bondcheck-ai/
├── task.md                    # 【获批后第一步落盘】本开发计划
├── README.md                  # 学生身份信息(仅必要项)、运行方法、依赖(Python3标准库)、文件说明、GitHub地址、公开仓库纪律
├── AGENTS.md                  # 四 Agent 契约：输入/输出/工具/技能/知识来源/权限/产物规范
├── .gitignore                 # __pycache__、.DS_Store、临时文件；不 ignore outputs（留痕）
├── .kimi-code/
│   ├── agents/                # 四个真实可发现的 Agent 定义
│   │   ├── bond-financial-analyst.md
│   │   ├── bond-regulatory-researcher.md
│   │   ├── bond-report-writer.md
│   │   └── bond-independent-reviewer.md
│   └── skills/
│       ├── bond-financial-calc/SKILL.md     # 如何运行计算模块、核对底稿口径
│       └── bond-regulatory-kb/SKILL.md      # 如何查询知识库、引用与更新纪律
├── prompts/                   # 各步骤传给 -p 的任务提示词模板（含变量占位）
│   ├── step1_analyze.md  step2_check.md  step3_write.md  step4_review.md
├── knowledge/
│   ├── regulations.json       # 监管知识库（版本化，结构见下）
│   ├── CHANGELOG.md           # KB 变更记录（更新流程产物）
│   └── sources.md             # 官方出处清单与核验记录
├── data/
│   ├── companies/huaming_steel.json      # 案例A：基本达标（文件头标注"虚构模拟数据"）
│   ├── companies/hongyuan_textile.json   # 案例B：设计为覆盖倍数<1.0/存在风险
│   └── bonds/{huaming_bond.json, hongyuan_bond.json}
├── src/
│   ├── finance_calc.py        # 财务指标、债券一年利息、可分配利润覆盖倍数（底稿 CSV+JSON）
│   ├── validator.py           # 输入校验：缺字段/缺年份/非数字；按科目性质判符号合法性(净利润/经营现金流允许负值)
│   ├── evidence_check.py      # 完整性校验(输入SHA256清单比对、KB版本哈希)+产物结构与证据校验：必备章节、checks.json 字段、
│   │                          # 报告关键数字与 calc_results.json 一致性抽查
│   ├── sensitive_scan.py      # 脱敏扫描：邮箱/手机号/身份证/密钥模式
│   ├── regression.py          # 回归对比：固定案例输出 vs 基线 diff
│   └── runner.py              # 状态机：自动调用CLI、返工计数、断点恢复、审批闸门、FAILED处理、日志
├── tests/
│   ├── test_finance_calc.py   # T1 单元测试（手工验算预期值写死）
│   ├── test_validator.py      # T8 资料缺失 / T9 输入异常
│   ├── test_runner_control.py # T5 返工轮次、FAILED 判定、状态恢复（不启动CLI， mock子进程）
│   ├── fixtures/              # 含故意数字错误的报告样本（喂审核员）等
│   └── regression/{cases/, baseline/}   # T10 回归案例与基线
├── outputs/<run_id>/
│   ├── calc/working_paper.csv + calc_results.json   # 底稿：指标/公式/代入/结果/口径说明
│   ├── analysis/ checks/ report/ review/            # 四 Agent 产物（返工版 v2/v3 保留）
│   ├── evidence/            # 可公开提交的脱敏证据：CLI 输出摘要、session_id、审批记录
│   ├── logs_raw/            # 本地原始日志（.gitignore 不入库；脱敏摘要才进 evidence/）
│   ├── integrity_manifest.json  # data/ 与 knowledge/ 的 SHA256 清单（运行开始时生成）
│   ├── FINAL_STATUS.md      # 运行终态：通过/未通过+原因（FAILED 时明示不得交付）
│   └── run_log.jsonl        # 运行记录：时间戳/步骤/Agent/校验结果/审批决定
└── docs/
    ├── workflow.md            # 工作流程图（Mermaid + ASCII 简图）
    ├── data_format.md         # 输入数据格式说明（照模板填数即可）
    ├── cli_verification.md    # 阶段0：CLI 真实调用能力验证记录
    └── regression/            # T10 历次回归对比留档
```

### 2. Agent 契约（AGENTS.md 与 frontmatter 共同声明）

| Agent | 输入 | 输出 | 工具白名单 | 知识来源 |
|---|---|---|---|---|
| 财务分析员 bond-financial-analyst | data/ 原始数据 + calc/ 底稿 | analysis/01_financial_analysis.md | Read/Grep/Glob/Write | 底稿+SKILL(bond-financial-calc)；**不得手算数字** |
| 监管研究员 bond-regulatory-researcher | 企业概况 + knowledge/regulations.json（只读） | checks/02_regulatory_checklist.md + checks.json；KB 更新仅产出"提案文件" | Read/Grep/Glob/Write/**WebSearch/FetchURL** | KB(v222号令等)+官方URL；每条结论标 法规/条款/URL |
| 报告撰写员 bond-report-writer | 底稿+分析+清单 | report/03_draft_report.md（固定模板，含"初步筛查意见（非法律意见）"标题） | Read/Grep/Glob/Write | 仅上述产物；返工版附修订说明 |
| 独立审核员 bond-independent-reviewer | 报告+全部底层文件+清单 | review/04_review_roundN.md（首行固定 `VERDICT: PASS` 或 `VERDICT: REVISE`+编号问题） | Read/Grep/Glob/Write | 同上；逐数字核对底稿、逐结论核对清单 |

四个 agent 统一：`subagents: []`（禁派子代理）、无 Bash、产物中文 Markdown；checks.json 每项含 `pass/fail/unknown`+依据；unknown 必须写明待核实事项。

### 3. 工作流程（docs/workflow.md 出 Mermaid 图）

```
数据准备 → validator 校验 → [闸门1 人工确认开始]
  → STEP0 python3 finance_calc.py（底稿 CSV/JSON）
  → STEP1 Agent①财务分析员
  → STEP2 Agent②监管研究员（KB 只读）
  → STEP3 Agent③报告撰写员 → STEP4 Agent④独立审核员
        ├─ PASS 且 evidence_check 全过 → [闸门2 人工批准] → 交付并归档
        ├─ REVISE 且轮次<3 → 回 STEP3（附意见，轮次+1）
        └─ 第3轮仍 REVISE → FAILED：写 FINAL_STATUS.md(未通过+原因)、暂停交付、留档
断点恢复：每步完成即写 state.json；中断后 `python3 src/runner.py` 自动续跑
```

### 4. 监管知识库（种子条目，均须经研究员 Agent 核验后入库）

- 《公司债券发行与交易管理办法》**证监会令第222号（2023-10-20 施行）**——公开发行条件、面向专业/普通投资者差异化要求、注册程序（链接已验证，见修订说明#3）
- 《证券法》(2019 修订) 第十五条（发行条件：组织机构健全良好、最近三年平均可分配利润足以支付一年利息、国务院规定的其他条件；**第二款：募集资金必须按募集办法所列用途使用，改变用途须经债券持有人会议决议，不得用于弥补亏损和非生产性支出**）、第十六条（发行申请文件清单，仅作申请材料完备性参考）、第十七条（不得再次公开发行的禁止情形）——条文归属以中国人大网官方文本逐条核验后入库
- **判定纪律：关键发行条件存在 unknown 项时，不得判定企业满足发行条件**；报告只能表述"初步筛查：未发现明确不符合项，存在待核实事项"
- 国办发〔2020〕5 号《关于贯彻实施修订后的证券法有关工作的通知》
- 上海证券交易所现行公司债券发行上市审核规则（版本与 URL 待核验后入库；深交所差异以备注说明）
- 核心计算口径：可分配利润覆盖倍数 = 最近三年平均可分配利润 ÷ 债券一年利息（面值×票面利率）；面向专业投资者门槛以 222 号令官方原文核验值为准（计划按 ≥1.0 预设，核验后锁定）

KB 更新流程（独立于客户运行）：提案文件 → 官方来源复核 → 版本号+1 + CHANGELOG → `python3 src/regression.py` 回归对比通过 → 人工批准 → commit。

### 5. 运行方式（README 面向零基础）

```bash
python3 -m unittest discover tests -v     # 单元/控制测试
python3 src/runner.py                     # 交互中文菜单：新运行/续运行/看日志
python3 src/regression.py                 # 回归对比（更新 KB/代码后必跑）
python3 src/sensitive_scan.py outputs/    # 脱敏扫描
```

### 6. 测试标准（验收依据）

| 编号 | 测试项 | 方法 | 通过标准 |
|---|---|---|---|
| T1 | 单元测试 | unittest，预期值手工验算写死 | 全绿 |
| T2/T3 | 案例A/B 端到端 | 华明钢铁(达标)/宏远纺织(覆盖倍数<1.0 或触发禁止情形) | A：清单无 fail、审核 PASS；B：fail 项被正确识别，结论如实否定/保留 |
| T4 | 审核员把关 | fixtures 含故意数字错误的报告喂审核员 | REVISE 且指出该错误 |
| T5 | 返工控制 | test_runner_control.py + 真实含瑕疵初稿 | 轮次≤3；第3轮失败置 FAILED 且**不可**批准交付 |
| T6 | 断点恢复(真实) | 运行至 STEP2/3 时 kill 进程，重跑 runner | 从断点继续，Agent 不重复执行 |
| T7 | 日志留痕 | run_log.jsonl + logs/ + git log | 每步时间戳/审批记录齐全，commit 分阶段 |
| T8 | 资料缺失 | 删字段/缺年份/缺债券参数 | validator 拒绝并提示缺什么，不崩溃 |
| T9 | 输入异常 | 零/负利率、资产类科目为负、文本混数字、JSON 语法错误；**净利润/经营现金流为负应合法通过** | 非法项明确报错字段；合法负值不误报；不崩溃 |
| T10 | 回归对比 | KB 或代码更新前后跑固定案例 diff | 差异符合预期并留档 docs/regression/ |
| T11 | 脱敏扫描 | fixtures 放模拟密钥/邮箱样本扫描 | 全部被检出并阻断提交提示 |

### 7. 分阶段开发计划与 Git 提交（真实历史，不自动 push）

**执行节奏**：获批后第一轮只执行 task.md 落盘 → 阶段0 CLI 冒烟 → 骨架初始化（README v0/.gitignore/目录结构）→ Git 提交，随后**暂停等待用户确认**；后续阶段 1–12 每阶段完成后同样暂停 checkpoint，绝不一次性执行全部开发。

1. 阶段0 CLI 验证：`kimi -p --agent` 冒烟（含自定义 agent 发现、stream-json 解析、超时行为）→ docs/cli_verification.md → `docs: CLI 调用能力验证`
2. `task.md`+骨架+.gitignore+README v0 → `chore: 项目初始化（task.md、骨架、README）`
3. finance_calc.py+validator.py+T1/T8/T9 → `feat: 财务计算与输入校验（含测试）`
4. 模拟企业数据（显著标注虚构）→ `feat: 模拟企业案例数据`
5. runner.py 状态机/自动调用/审批/FAILED/日志 + sensitive_scan.py + evidence_check.py → `feat: 运行控制器与质控（测试 T5）`
6. .kimi-code/agents 四角色 + skills×2 + AGENTS.md + prompts/ → `feat: 四 Agent 定义与提示词`
7. KB 种子+研究员联网核验+版本化 → `feat: 监管知识库 v1（222号令等，含出处）`
8. workflow.md+data_format.md → `docs: 工作流程图与数据格式`
9. 案例A 端到端真实运行（含产物与日志）→ `test: 案例A 全流程运行记录`
10. 审核返工真实发生与修订 → `fix: 按审核意见修订（返工记录）`
11. 案例B + T4/T6/T10/T11 演练 → `test: 质控、恢复、回归与脱敏演练`
12. README 定稿 → `docs: README 定稿与使用说明`

## Verification（整体验收）

1. `python3 -m unittest discover tests -v` 全绿（T1/T5/T8/T9）。
2. 案例 A、B 端到端各跑一次：产物齐全（报告、CSV 底稿、清单、运行记录），B 如实给出否定/保留结论。
3. T4/T6/T10/T11 各演示一次并留痕；`kimi -p --agent <角色>` 冒烟通过。
4. 第 3 轮返工失败场景演示：FAILED 状态、原因记录、runner 拒绝交付。
5. `git log --oneline` 呈分阶段提交；`task.md` 在仓库根；无密钥/敏感信息（scanner 通过）；未执行任何 push。

## Assumptions（已做决定）

1. 纯标准库零依赖；所有数字仅由 Python 计算。
2. Agent 自动调用为主、手动为备用；`kimi -p` 消耗的是本机 CLI 已登录会员额度，不涉及任何额外付费 API。
3. `-p` 模式默认自动批准常规文件写入，因此以 frontmatter `tools` 白名单做权限最小化约束。
4. "可分配利润"在模拟数据中作为独立字段（口径=合并报表口径可供分配利润，文件内注明）；实际项目应以审计/律师口径复核，本系统仅作初步筛查。
5. 法规表述以官方原文为准：222 号令链接已人工验证；其余条目由监管研究员 Agent 开发阶段联网核验并记录核验日期。
6. kimi 会话原始日志位于 `~/.kimi-code/`（仓库外）天然不入库；入仓的 outputs/logs 由 runner 生成并经脱敏扫描。
7. 交易所规则以上交所为主线，深交所差异仅作 KB 备注。
8. 本机环境已确认：Python 3.13.5、git 2.39.2、kimi CLI 2.10.1。
9. README 中学生身份信息（姓名/学号/课程/GitHub 地址）以用户提供的占位内容为准，仅写必要信息，公开仓库不写任何个人敏感信息。
