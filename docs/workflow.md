# 工作流程图（与 src/runner.py 实际逻辑一致）

> 本图逐节点对应 `RunController.run()`（src/runner.py）的真实执行路径。
> 阅读方式：菱形 = 判断/人工审批；圆角框 = 动作；方框 = 产物；粗线框 = 终态。

## Mermaid 流程图

```mermaid
flowchart TD
    START([启动: python3 src/runner.py 或 scripts/run_case_a.py]) --> T1{state.json 存在<br/>且状态为 IN_PROGRESS/PAUSED?}
    T1 -- 是 --> RESUME[断点恢复: 清除暂停标记<br/>已完成步骤不重复执行]
    T1 -- 否 --> NEW[创建运行 outputs/&lt;run_id&gt;/<br/>登记输入与知识库 SHA256]
    RESUME --> G1{闸门1 人工确认开始?<br/>prompter 实际询问}
    NEW --> G1
    G1 -- 拒绝 --> P1[(PAUSED: 人工拒绝开始)]
    G1 -- 确认 --> LOCK[运行期锁定: 输入+知识库+计算产物+已完成产物<br/>chmod 只读 + SHA256 校验]
    LOCK --> CALC[calc: validator 校验输入<br/>→ finance_calc.py 计算底稿<br/>→ 覆盖倍数初筛结论]
    CALC --> A1[analyze: Agent①财务分析员<br/>kimi -p --agent=bond-financial-analyst<br/>产物 analysis/01_financial_analysis.md]
    A1 --> V1{产物结构校验 + 完整性校验}
    V1 -- 失败 --> P2[(PAUSED: 产物缺失/结构错误/被修改)]
    V1 -- 通过 --> H1[登记产物哈希<br/>evidence/analyze.json]
    H1 --> A2[check: Agent②监管研究员<br/>kimi -p --agent=bond-regulatory-researcher<br/>产物 checks/02_regulatory_checklist.md + 02_checks.json<br/>依据 knowledge/regulations.json 逐项 pass/fail/unknown]
    A2 --> V2{产物结构校验 + 完整性校验}
    V2 -- 失败 --> P2
    V2 -- 通过 --> H2[登记产物哈希 evidence/check.json]
    H2 --> LOOP{round = 1..3}
    LOOP --> A3[write: Agent③报告撰写员<br/>kimi -p --agent=bond-report-writer<br/>产物 report/03_draft_report.md<br/>逐字引用底稿展示值]
    A3 --> V3{结构/完整性/数字引用校验}
    V3 -- 失败 --> P2
    V3 -- 通过 --> H3[登记产物哈希 evidence/write.json]
    H3 --> A4[review: Agent④独立审核员<br/>kimi -p --agent=bond-independent-reviewer<br/>产物 review/04_review_roundN.md<br/>首行 VERDICT: PASS 或 REVISE]
    A4 --> V4{结构/完整性/VERDICT 解析}
    V4 -- 失败 --> P2
    V4 -- 通过 --> H4[登记产物哈希 evidence/review.json]
    H4 --> VD{VERDICT?}
    VD -- REVISE 且 round&lt;3 --> RW[round+1 返工<br/>回到 write, 附审核意见]
    RW --> LOOP
    VD -- REVISE 且 round=3 --> F1[(FAILED: 三轮审核仍不通过<br/>FINAL_STATUS 明示不得交付)]
    VD -- PASS --> TAM{Python 重算覆盖倍数<br/>与底稿一致性校验}
    TAM -- 不一致 --> F2[(FAILED: 计算产物与输入不一致)]
    TAM -- 一致 --> G2{闸门2 人工批准交付?<br/>提示质量PASS与发行初筛结论<br/>两者分列、相互独立}
    G2 -- 驳回 --> P3[(PAUSED: 人工驳回交付)]
    G2 -- 批准 --> SCAN[脱敏扫描 evidence/calc/analysis/<br/>checks/report/review]
    SCAN -- 发现敏感信息 --> P4[(PAUSED: 禁止交付<br/>原始日志仅留本地 logs_raw/)]
    SCAN -- 通过 --> DLV[(DELIVERED<br/>FINAL_STATUS.md 分列<br/>质量审核结论与发行条件初筛)]
```

## ASCII 简图

```
                 ┌──────────────────────────────────────────────┐
                 │ 启动 runner：新运行 或 断点恢复（不重复已完成） │
                 └───────────────────┬──────────────────────────┘
                                     ▼
              ◇ 闸门1【人工确认开始】──拒绝──→ (PAUSED: 人工拒绝开始)
                                     │确认
                                     ▼
        锁定只读（输入/知识库/计算产物/已完成产物 + SHA256 校验）
                                     ▼
   calc：validator 校验 → finance_calc.py 底稿 → 覆盖倍数初筛（Python 判定）
                                     ▼
        Agent①财务分析员 ──产物/完整性校验──失败→ (PAUSED)
                                     │通过：登记哈希+证据
                                     ▼
        Agent②监管研究员（KB 只读，逐项 pass/fail/unknown）
                                     ▼
        Agent③报告撰写员 ──结构/完整性/数字引用校验──失败→ (PAUSED)
                                     ▼
        Agent④独立审核员 ──VERDICT 解析──失败→ (PAUSED)
                                     ▼
                    ┌──── VERDICT: REVISE ────┐
                    │ round<3：round+1 回 write（返工）│
                    │ round=3：(FAILED 三轮不过，不得交付)  │
                    └──── VERDICT: PASS ──────┘
                                     ▼
              Python 重算覆盖倍数与底稿比对 ──不一致→ (FAILED)
                                     ▼
     ◇ 闸门2【人工批准交付】（质量PASS ≠ 发行条件通过，分列提示）
                       │驳回            │批准
                       ▼                 ▼
        (PAUSED: 人工驳回)      脱敏扫描 ──命中→ (PAUSED: 禁止交付)
                                         │通过
                                         ▼
                              (DELIVERED + FINAL_STATUS.md)
```

## 失败与恢复语义（如实记录，不伪造成功）

| 情形 | 终态/处理 | 记录位置 |
|---|---|---|
| 人工拒绝开始/驳回交付 | PAUSED | state.json `pause_reason`、run_log.jsonl |
| CLI 调用失败/超时/产物缺失 | 重试 1 次后仍失败 → PAUSED | evidence/<step>.json（ok=false）、run_log |
| 完整性破坏（输入/知识库/产物被改） | PAUSED | verify_integrity 问题列表逐条记录 |
| 第 3 轮审核仍 REVISE | FAILED（不得交付） | FINAL_STATUS.md、evidence |
| 计算产物与原始输入不一致 | FAILED | FINAL_STATUS.md |
| 脱敏扫描命中 | PAUSED（禁止交付） | run_log `scan_findings` |
| 中断（额度耗尽/关机等） | 重新运行即断点续跑 | state.json 每步完成即写 |

## 关键纪律

1. **质量审核 PASS ≠ 发行条件通过**：两者在 FINAL_STATUS.md 分列；条件不满足但如实揭示风险的报告也可通过质量审核并交付。
2. **发行条件的数值判定只由 Python 作出**（calc_results.json）；Agent 不得修改数字、原始输入与知识库（只读锁定 + 哈希校验，含已完成产物防覆盖）。
3. **unknown 不等于通过**：关键发行条件存在 unknown 时不得表述"满足发行条件"。
4. **原始 CLI 日志**仅存本地 `outputs/<run_id>/logs_raw/`（.gitignore 不入库）；入库的是脱敏证据 `evidence/` 与各产物。
