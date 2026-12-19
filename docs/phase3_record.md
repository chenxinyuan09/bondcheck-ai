# 阶段3 测试记录：运行控制器

- 日期：2026-12-19（CST）
- 说明：阶段3 代码主体（runner.py / evidence_check.py / sensitive_scan.py）于 12-18 完成，因会员额度耗尽中断于测试环节；12-19 从中断处继续，完成测试、修复与验证，未重写已完成代码。
- 测试命令：`python3 -m unittest discover tests`
- **结果：80 项全部通过**（原 53 项保持通过 + 新增 27 项：控制器 11、证据校验 11、脱敏扫描 5）

## 一、交付物

| 文件 | 职责 |
|---|---|
| src/runner.py | 状态机（gate1→calc→analyze→check→write→review↺→gate2→扫描→交付）；subprocess 调用 `kimi -p "<提示词>" --agent=<名字> --output-format stream-json`（仅本机 CLI，无付费 API）；输入/知识库/计算产物只读锁定（chmod）+ SHA256 完整性校验；断点恢复；人工审批闸门；FAILED/PAUSED/DELIVERED 终态 |
| src/evidence_check.py | 审核结论首行格式（VERDICT: PASS/REVISE）、必备章节、checks.json schema（pass/fail/unknown）、报告必须逐字引用底稿展示值、用原始输入重算覆盖倍数防篡改 |
| src/sensitive_scan.py | 邮箱/手机号/身份证号/私钥/sk-/AKIA/ghp_/Bearer 模式扫描；手机号加数字边界避免误伤全精度浮点数 |

## 二、测试暴露并修复的真实问题（调试留痕）

| # | 问题 | 发现方式 | 修复 |
|---|---|---|---|
| 1 | `_mark_done("calc")` 用 "done" 覆盖 steps["calc"] 中保存的底稿哈希字典，导致 `verify_integrity` 取值时报 AttributeError | 编写控制器测试时发现设计冲突 | 底稿哈希改存 `state["calc_sha256"]` 独立键 |
| 2 | review 提示词中 `REVIEW_ARTIFACT` 占位符从未替换（审核 Agent 会写错路径） | 代码走查 | `_build_prompt` 按步骤显式替换（review/check/analyze/write 分别处理） |
| 3 | 重试循环里 `last` 在产物缺失修正前赋值，最终失败信息可能丢失"产物缺失"原因 | 代码走查 | `last` 在修正后赋值 |
| 4 | 调用已成功但结构校验失败时，evidence 仍写 `ok: True`（记录不诚实） | 自查（要求6"不得伪造成功"） | evidence 统一写 `ok=not failed` 及 `structure_errors` 明细 |
| 5 | 断点恢复时残留 PAUSED 状态，主流程在 calc/analyze/check 后误判提前返回 | `test_resume_skips_completed_steps` 失败 | run() 入口将 PAUSED 重置为 IN_PROGRESS 并清除 pause_reason |
| 6 | 手机号正则将全精度浮点数（如 7.671957671957672）误判为手机号，拦截交付 | 集成测试扫描发现 5 处误报 | 手机号/身份证加 `(?<!\d)` 边界断言 |
| 7 | check 步骤提示词落入 generic 替换分支引发 KeyError: 'check' | 首轮测试 7 个 ERROR | check 提示词路径已显式给出，直接返回 |

## 三、关键行为实测（真实运行产物摘录，mock 调用器）

**三轮审核全 REVISE → FAILED（返工上限控制）：**

```text
状态：FAILED（第 3 轮审核仍不通过（VERDICT: REVISE））
质量审核结论（独立审核员，报告质量）：{'1': 'REVISE', '2': 'REVISE', '3': 'REVISE'}
发行条件初筛（Python 强制计算，与质量审核相互独立，不得混淆）：
  - 可分配利润覆盖倍数：7.67 倍（门槛≥1.0）→ 满足
⚠️ 本运行未通过质量审核，不得作为合格报告交付。
run_log 事件序列：review_verdict(REVISE)×3 → rework×2 → failed
```

**质量与发行条件独立性（要求4）实测**：案例B（hongyuan）mock 运行 → 状态 DELIVERED，FINAL_STATUS 同时显示"质量审核 PASS"与"覆盖倍数 0.45 倍 → 不满足门槛"——正确揭示风险的报告通过质量审核并可交付，两者不混淆。

**诚实失败记录（要求6）**：模拟 CLI 故障（exit=1）→ 状态 PAUSED，run_log 记录 2 次 `agent_failed`（首次+重试），evidence/check.json `ok: false`，无 `delivered` 事件。产物缺失、输入被篡改（chmod 恢复写权限后改数）、知识库被篡改（版本号 1→99）均被哈希校验捕获并如实记录。

**断点恢复（要求9）**：check 步骤失败后恢复运行 → calc 与 analyze 未重复执行（history 中 calc 仅 1 条；spy 调用器无 financial-analyst 记录），从断点继续至 DELIVERED。

## 四、模拟声明（重要）

控制器单元测试全部使用**模拟调用器（MockInvoker）**：产物本地生成并标注"【模拟 mock，非真实 Agent 输出】"，session_id 为 `mock-session-000`。**这些测试验证的是控制逻辑，不是真实端到端 AI 运行**。真实 CLI 调用链路仅在阶段0 完成能力级验证（`docs/cli_verification.md`）；四 Agent 的正式定义与真实端到端运行分别属于阶段6/阶段9。

## 五、公开仓库纪律落实

- 原始 CLI 输出只写 `outputs/<run_id>/logs_raw/`（.gitignore 已排除，不入库）；
- 入库证据为 evidence/ 下结构化摘要（步骤、agent、exit_code、session_id、时间戳、产物路径、校验明细），交付前经 sensitive_scan 扫描；
- 手机号边界修复同时保证了全精度底稿数值不会被误报拦截。
