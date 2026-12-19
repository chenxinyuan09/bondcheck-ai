# 阶段6 开发测试记录：工作流程图、数据格式定稿与案例A端到端真实运行

日期：2026-12-19 启动，2026-12-20 完成交付 ｜ 状态：完成 ｜ 测试：111 项全过（原 106 项 + 本阶段新增 5 项）

## 1. 文档定稿

- `docs/workflow.md`：Mermaid + ASCII 双流程图，逐节点对应 `RunController.run()`（src/runner.py）——四 Agent、闸门1/闸门2 两道人工作业审批、审核返工上限 3 轮、FAILED/PAUSED 分支语义表、断点恢复、交付前脱敏扫描、运行期只读锁定与产物哈希保护。
- `docs/data_format.md`：零编程基础照模板填数说明（企业文件 12 个财务科目 + 三项监管证明信息；债券文件 5 个字段；金额万元、利率百分数输入计算时 ÷100；勾稽与年份连续规则）。本阶段定稿版取代阶段2的初版说明。
- `README.md`：补充完整目录说明、三条运行命令、输出文件清单（含能否入库标注）、进度勾选。

## 2. 真实运行驱动：`scripts/run_case_a.py`

- 真实调用四个 Kimi Code Agent（`kimi -p "<提示词>" --agent=<名字>`，消耗本机会员额度），不使用 mock/预写产物。
- 两道人工作业审批采用**审批文件交互**：闸门请求原文打印并由人写入 yes/no 后重跑续跑；审批一次性消费（读取即删），脚本绝不自动批准；`GatePending` 时如实记录 `gate_pending` 事件并保持 IN_PROGRESS 断点。
- 单元测试 5 项（mock 调用器，不耗额度）：缺文件暂停、yes/no 消费、乱码不消费、中断-续跑全链路（闸门1 与闸门2 为独立两次人工确认，首次中断零 Agent 调用）。

## 3. 案例A端到端真实运行记录（run-20261219-201709）

### 3.1 时间线与真实调用证据（evidence/*.json；原始日志仅存本地 logs_raw/，.gitignore 排除）

| 步骤 | Agent | session_id | 耗时 | 退出码 |
|---|---|---|---|---|
| 闸门1 | —（人审批） | — | 20:17:09 | 批准 |
| calc | finance_calc.py（Python） | — | 即时 | 覆盖倍数 7.6720，满足 |
| analyze | bond-financial-analyst | session_be690542-4a82-4d4c-b3f0-10ca3fe9b140 | 43.1s | 0 |
| check | bond-regulatory-researcher | session_c00a3375-b60b-4f1b-a2cf-f870ffa7b633 | 108.5s | 0 |
| write | bond-report-writer | session_282eb6ba-ae04-4024-8840-5b249b3eaa5e | 136.7s | 0 |
| review | bond-independent-reviewer | session_1708b5fa-3777-40c5-94a4-11ce0359f65c | 26.6s | 0 |
| 闸门2 | —（人审批） | — | 2026-12-20 00:35 | 批准 |
| 交付 | 脱敏扫描 0 命中 | — | — | DELIVERED |

- 四 Agent 各调用 1 次，无重试、无返工；审核第 1 轮 `VERDICT: PASS`（review/04_review_round1.md 含数字一致性/结论一致性/结构完整性/风险揭示/纪律五方面核对）。
- Skills 使用：四 Agent 均经项目级 `.kimi-code/skills/`（bond-financial-calc / bond-regulatory-kb）工作，其产物口径（展示值两位小数、unknown 不视为通过、引用格式）与 Skill 规范一致；发现性与配置验证见阶段4记录。
- 状态机：`state.json` 记录 steps/reviews/issuance_screen/kb v1.0.0；`run_log.jsonl` 14 条事件含时间戳；恢复前 `verify_integrity()` 0 问题。
- 中断与恢复（真实发生）：闸门2 前因等待人工审批退出（退出码 3），次日经人批准后断点续跑，未重复任何 Agent 调用、未新建运行编号。

### 3.2 数字核对（独立手工复核，不引用 Agent 结论）

- 债券一年利息 = 150000 × 4.2 ÷ 100 = **6300.00 万元**；最近三年平均可分配利润 = (42000+47000+56000)÷3 = **48333.33 万元**；覆盖倍数 = **7.67 倍**（全精度 7.6720 ≥ 门槛 1.0）。
- 报告全部关键数字与 `calc_results.json` 展示值一致（覆盖倍数三项 + 逐年资产负债率 55.00/54.00/52.00%、流动比率、速动比率、毛利率、净利率、ROE、增长率、可分配利润、勾稽差异 0.00 万元）。
- 透明披露：底稿 2024 年"经营现金流动负债比 28.57%"未在报告引用（报告仅引区间端点 28.33%/29.70%），不构成错数；报告引用数字零错误。

### 3.3 结论核对（与案例证据、知识库纪律一致）

- 监管清单 11 项：**9 pass / 0 fail / 2 unknown**——unknown 为 CB-222-14-2（注册制程序）与 SEC-16（申报材料清单），按知识库属程序/材料要求、不阻断初筛；报告与清单均明示"未知不等于通过"及待核实事项。
- 证据字段一致性：org_status.evidence_provided=true、existing_defaults.status=none、historical_proceeds_changes.has_changes=false、用途不含"弥补亏损"——与各项 pass 结论一一对应；未因"预期A通过"而修改任何核查结果。
- `FINAL_STATUS.md` 分列质量审核结论（PASS）与发行条件初筛（7.67 倍→满足），两者未混淆。

### 3.4 交付

- 2026-12-20 00:35 闸门2 批准后：Python 重算比对通过 → 脱敏扫描 0 命中 → **DELIVERED**。
- 入库产物：`calc/`、`analysis/`、`checks/`、`report/`、`review/`、`evidence/`、`state.json`、`run_log.jsonl`、`FINAL_STATUS.md`；`logs_raw/` 未入库（git check-ignore 验证）。

## 4. 回归与扫描

- `python3 -m unittest discover tests`：Ran 111 tests，OK（阶段5的106项全部保持通过 + 驱动测试5项）。
- `python3 src/sensitive_scan.py .`：0 命中。
- 修复记录（本阶段测试开发中）：`test_interrupt_then_resume` 两处设计修正——resume 须用新调用器并预期闸门2 二次暂停（首次运行实际停在闸门1，断言相应更新）。

## 5. 真实/mock 与额度声明

- 本阶段真实运行仅案例A一次（4 次真实 Agent 调用）；控制器与驱动测试仍为 mock，与真实运行严格区分。
- 无额外付费 API；额度消耗为本机 Kimi Code 会员额度。

## 6. Git 提交

- 独立提交（不 push）：`test: 案例A端到端真实运行与工作流程图（阶段6，111项测试全过）`
