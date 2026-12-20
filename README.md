# BondCheck AI — 基于多智能体协作的企业债券发行可行性智能评估平台

> "AI Coding in Finance" 课程期末个人作业项目

## 项目简介

BondCheck AI 面向券商债券承销部门与企业融资部门，根据企业最近三年财务数据和拟发行债券参数，分析企业财务状况、核查发行条件、识别风险，并生成**发债可行性初步筛查意见**。

- **业务范围**：仅覆盖中国境内一般工商企业、面向专业投资者、公开发行普通公司债券。
- **技术方案**：Python 3 标准库（零第三方依赖）+ 四个真实运行的 Kimi Code Agent（财务分析员 / 监管研究员 / 报告撰写员 / 独立审核员）。
- **重要声明**：系统输出为初步筛查意见，不构成法律意见或投资建议；所有数值仅由 Python 计算，Agent 只做解读。

## 学生信息（公开仓库仅填写必要信息）

- 姓名 / 学号：【提交前填写】
- 课程：AI Coding in Finance（期末个人作业）
- GitHub 仓库：【提交前填写】

## 依赖与运行环境

- Python 3.8+（仅标准库，无需 `pip install` 任何东西）
- Kimi Code CLI（本机已登录，调用消耗本机会员额度，不使用任何额外付费 API）

## 快速开始

```bash
python3 -m unittest discover tests -v     # 运行单元/控制测试（不消耗会员额度）
python3 src/runner.py                     # 启动评估流程（交互式中文菜单）
python3 scripts/run_case_a.py             # 案例A（华明钢铁）端到端真实运行（消耗会员额度）
```

系统要求：Python 3.8+（纯标准库，无需 `pip install`）、本机已登录的 Kimi Code CLI。

## 项目目录说明

```
bondcheck-ai/
├── README.md / task.md / AGENTS.md   # 项目说明 / 开发计划 / 四 Agent 工作契约
├── data/                             # 输入数据（全部为明确标注的虚构模拟数据）
│   ├── companies/                    # 企业文件：三年财务 + 监管证明信息（JSON）
│   └── bonds/                        # 债券文件：发行总额/票面利率/用途（JSON）
├── knowledge/                        # 监管知识库（regulations.json 运行期只读）
│   ├── sources.md                    #   官方出处与逐字核验记录
│   └── CHANGELOG.md                  #   版本变更（更新须人工批准）
├── src/                              # Python 源码（纯标准库）
│   ├── validator.py                  #   输入校验（缺字段/负数科目/勾稽/年份连续）
│   ├── finance_calc.py               #   财务指标、利息、覆盖倍数（唯一计算来源）
│   ├── runner.py                     #   运行控制器：状态机/CLI调用/审批/断点恢复
│   ├── evidence_check.py             #   产物结构校验、VERDICT 解析、数字引用核对
│   └── sensitive_scan.py             #   交付前脱敏扫描
├── .kimi-code/
│   ├── agents/                       # 四个真实 Kimi Code Agent 定义
│   └── skills/                       # 两个项目级 Skills（Agent 工作时实际加载）
├── prompts/                          # 四个步骤的任务提示词模板（runner 加载）
├── scripts/run_case_a.py             # 案例A端到端真实运行驱动（文件式双闸门人工审批）
├── tests/                            # 单元/控制器/知识库测试（mock 与真实严格区分）
├── docs/                             # 工作流程图、数据格式说明、各阶段真实记录
└── outputs/<run_id>/                 # 每次运行的产物（logs_raw/ 不入库）
```

## 一次运行会产生什么（outputs/<run_id>/）

| 路径 | 内容 | 能否提交 Git |
|---|---|---|
| `calc/calc_results.json`、`working_paper.csv` | Python 财务底稿：原始输入/公式/代入/结果/单位 | 可（脱敏扫描后） |
| `analysis/01_financial_analysis.md` | Agent①财务分析员产物 | 可 |
| `checks/02_regulatory_checklist.md`、`02_checks.json` | Agent②监管研究员逐项核查（pass/fail/unknown+依据） | 可 |
| `report/03_draft_report.md` | Agent③报告撰写员的初步筛查意见 | 可 |
| `review/04_review_round<N>.md` | Agent④独立审核员结论（首行 VERDICT: PASS/REVISE） | 可 |
| `evidence/*.json` | 每步真实调用证据：session_id/耗时/退出码/校验结果 | 可 |
| `state.json`、`run_log.jsonl`、`FINAL_STATUS.md` | 状态机快照、时间戳日志、终态（质量审核与发行初筛分列） | 可 |
| `logs_raw/` | 原始 CLI 日志（可能含敏感内容） | **不可**（.gitignore 已排除） |

## 详细文档

- 工作流程图（与 runner.py 逐节点一致）：[docs/workflow.md](docs/workflow.md)
- 输入数据照模板填数说明：[docs/data_format.md](docs/data_format.md)
- 各阶段真实开发测试记录：`docs/phase*_record.md`；CLI 能力验证：[docs/cli_verification.md](docs/cli_verification.md)
- 开发计划：[task.md](task.md)

## 当前进度

- [x] 开发计划获批并落盘（task.md）
- [x] 阶段0：CLI 无头调用能力冒烟测试（docs/cli_verification.md）
- [x] 项目骨架初始化
- [x] 阶段1：财务计算与输入校验（finance_calc.py / validator.py，53 项单元测试全过，见 docs/phase1_record.md）
- [x] 阶段2：模拟企业数据（案例A 达标 / A2 证明缺失 / B 风险案例，手工复核一致，见 docs/phase2_record.md 与 docs/case_design.md）
- [x] 阶段3：运行控制器（runner.py 状态机/CLI 调用/审批/断点恢复 + 证据校验 + 脱敏扫描，80 项测试全过，见 docs/phase3_record.md；控制器测试用 mock 调用器，非真实端到端 AI 运行）
- [x] 阶段4：四 Agent 定义（.kimi-code/agents/）+ 项目级 Skills×2 + AGENTS.md 契约 + prompts/ 模板（runner 改为模板加载，90 项测试全过；4/4 Agent 真实可发现，见 docs/phase4_record.md）
- [x] 阶段5：监管知识库 v1.0.0（《证券法》+《公司债券发行与交易管理办法》222号令，2026-12-19 经官方渠道逐字核验，15 条含类别/阈值/出处纪律；审核员产物防篡改加固——产物哈希登记+运行期只读，106 项测试全过，见 docs/phase5_record.md、knowledge/sources.md）
- [x] 阶段6：工作流程图与数据格式文档定稿（docs/workflow.md、docs/data_format.md）；案例A端到端真实运行 DELIVERED——四 Agent 各真实调用 1 次（session_id/耗时留痕 evidence/），第1轮审核 PASS，两道人工审批均由人实际确认，报告数字与 Python 底稿逐一核对一致，111 项测试全过（见 docs/phase6_record.md 与 outputs/run-20261219-201709/）
- [x] 阶段7：案例B（0.45倍未通过初筛+质量PASS双判断实证，逾期已结清区别判定正确）与案例A2（7项unknown不出具满足结论；真实CLI失败断点恢复）各端到端真实运行 DELIVERED；T4真实审核员错数识别（fixture标注注入）、T6断点恢复、T10回归基线（重算逐字节一致）、T11脱敏演示、返工上限mock标注演示均归档 docs/regression/；Skills实际加载证据6次读取确认；113项测试全过（见 docs/phase7_record.md）
- [ ] 阶段8+：README 定稿与使用说明（见 task.md 分阶段计划）

## 公开仓库纪律

- 不提交任何密钥、凭证或个人敏感信息；
- 运行产生的原始日志仅存本地 `outputs/<run_id>/logs_raw/`（已被 .gitignore 排除），入库的是脱敏后的 `evidence/`；
- 所有企业数据均为明确标注的虚构模拟数据；
- 仅本地提交，不自动推送 GitHub。
