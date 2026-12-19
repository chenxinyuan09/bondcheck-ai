# 阶段4 真实开发测试记录：四个正式 Agent、Skills、AGENTS.md 与 prompts

- 日期：2026-12-19（CST）
- 内容：`.kimi-code/agents/` 四个正式 Agent、`.kimi-code/skills/` 两个项目级技能、`AGENTS.md` 协作契约、`prompts/` 四份任务提示词模板、runner.py 提示词加载改造、接口一致性测试。

## 一、真实可发现性验证（证据）

**零额度发现性验证**（负例在 profile 解析阶段即报错，不消耗模型额度；命令：`kimi -p "测试" --agent=definitely-not-exist`）：

```text
初始（3/4 被发现）：
Available profiles: plan, agent, coder, explore, bond-financial-analyst, bond-regulatory-researcher, bond-report-writer
修复后（4/4 被发现）：
Available profiles: plan, agent, coder, explore, bond-financial-analyst, bond-independent-reviewer, bond-regulatory-researcher, bond-report-writer
```

**真实最小调用（本阶段唯一一次，控制额度消耗）**：

```text
$ kimi -p "列出你当前可用的项目级 skill（技能）名称清单，然后只回复两个字：就绪" --agent=bond-financial-analyst
EXIT=0
• 就绪
```

- 实证：项目级 agent 文件可作为主 Agent 被 CLI 真实加载并运行（阶段0语法 `--agent=<名字>` 有效）。
- Skills 可发现性：两个项目级技能 `bond-financial-calc`、`bond-regulatory-kb` 已出现在本会话 skill 目录（Project 作用域，workspace=/Users/yuan/aic/bondcheck-ai），与 Agent 会话共用同一发现机制；Agent 工作过程中的 skill 实际调用证据（stream-json 中的 Skill 工具事件）将在阶段9 端到端运行中留痕——本阶段不预支该证据。

## 二、真实缺陷发现与修复（留痕）

| 问题 | 发现方式 | 修复 |
|---|---|---|
| `bond-independent-reviewer` 未被 CLI 发现（3/4） | 零额度负例验证 | description 值含 ASCII 冒号+空格（`VERDICT: PASS`）导致 YAML frontmatter 解析失败、整个文件被跳过；值加引号修复 |
| 测试解析器对 `- item` 列表项处理缺陷（`AttributeError: str.append`）及 `subagents: []` 内联空列表 | 新增接口测试首轮 4 个 ERROR | 修复 frontmatter 解析器；并新增防回归断言（frontmatter 标量不得含未加引号的 `: `） |

## 三、与控制器接口一致性（静态测试保证，零额度）

新增 `tests/test_agents_config.py` 10 项测试，断言：

- 磁盘上恰好 4 个 agent 文件，且与 `runner.AGENTS` 注册表完全一致；
- 每个 agent：name/description 合规、tools 白名单 ⊆ {Read,Grep,Glob,Write,WebSearch,FetchURL}、不含 Bash/Edit/Agent/AgentSwarm、`subagents: []`；仅研究员持有 WebSearch/FetchURL；
- agent 正文声明的产物路径/章节与 `evidence_check.REQUIRED_SECTIONS`、`runner.ARTIFACTS` 一致（01_financial_analysis.md、02_regulatory_checklist.md、02_checks.json、03_draft_report.md、04_review_round<N>.md、VERDICT 首行格式）；
- 两个 SKILL.md 含 name/description 且正文非空壳（>500 字符），含知识库字段与"严禁编造"纪律；
- prompts/ 模板占位符齐全，格式化后无残留 `{...}`；
- AGENTS.md 含四 Agent 名与全部接口 token。

**runner.py 改造**：`_build_prompt` 由硬编码字符串改为读取 `prompts/step{1-4}_*.md` 模板（占位符 `company_path/run_dir/round/sections_*`），返工轮次修订指令保持在控制器中。改造后全部测试通过。

## 四、落实补充要求逐项对照

1. 四 Agent 为真实项目级配置（`.kimi-code/agents/*.md`），由控制器经真实 CLI 调用——非 Python 函数/模拟提示词替代；本轮已真实加载验证 ✅
2. 角色/输入/输出/步骤/工具/禁止事项在 agent 正文 + AGENTS.md 双声明，路径与 schema 同 runner/evidence_check 完全一致（静态测试锁定）✅
3. 财务分析员：禁止手算、数字只能引用底稿、增长率"不适用"须照抄底稿说明 ✅
4. 监管研究员：pass/fail/unknown + basis 证据缺口；unknown≠通过；知识库未覆盖严禁编造（本轮不伪造任何法规内容，知识库本体属阶段5）✅
5. 撰写员：区分法定条件（仅来自核查清单）与财务风险判断；报告声明初步筛查意见非法律意见 ✅
6. 审核员：无 Edit 工具、首行 VERDICT 格式、"质量通过≠条件满足"双向判据写入正文 ✅
7. Skills 真实可发现（目录已列出）且被 agent 正文与任务提示词要求实际加载；空壳检查在测试内 ✅
8. 未修改任何原始输入/计算产物/知识库；未调用付费 API；未编造运行证据 ✅
9. 真实验证与 mock 严格区分：真实调用仅 1 次（已记录），其余为静态/零额度验证；控制器 mock 测试仍标注"非真实 AI 运行" ✅
10. 测试 90/90 通过（原 80 + 新增 10）✅

## 五、运行方式（阶段4完成后）

Agent 由 runner 真实调用；手动验证单个 Agent 可用（会消耗少量额度）：
`kimi -p "<任务>" --agent=bond-financial-analyst`（其余三个同理，详见 AGENTS.md）。
