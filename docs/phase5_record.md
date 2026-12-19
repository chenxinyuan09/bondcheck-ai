# 阶段5 开发测试记录：监管知识库构建（v1.0.0）

日期：2026-12-19 ｜ 状态：完成 ｜ 测试：106 项全过（原 90 项 + 本阶段新增 16 项）

## 1. 法规核验（真实记录，非模型记忆）

- 核验日期全部为 **2026-12-19**，经官方渠道在线读取原文逐字核对：
  - 《中华人民共和国证券法》（2019年第二次修订，主席令第37号）——证监会 NERIS 法律法规数据库全文；
  - 《公司债券发行与交易管理办法》（证监会令第222号）——中国政府网《国务院公报》2023年第35号全文 + 证监会令第222号公布页。
- **重要甄别**：证监会官网 c106256 栏目旧页面为 2021年第180号旧版（页面抬头注明），已排除未采用；全部条文以国务院公报全文为准。甄别记录见 `knowledge/sources.md`。
- 关键边界核实：面向专业投资者公开发行的覆盖倍数门槛为 **1.0 倍**（证券法第十五条"足以支付公司债券一年的利息"）；222号令第十六条的 **1.5 倍** 是面向普通投资者亦可参与认购的更高资信标准，已在 KB 条目中显式标注"非本项目门槛"。

## 2. 知识库结构（knowledge/regulations.json，version 1.0.0）

- 每条含 15 个字段：唯一编号 id、类别 category、statutory（是否法定依据）、法规名称、发文机关、文号、条款、关键原文 quote、要旨、判断标准 standard、所需证明材料 evidence_required、数值阈值 threshold、官方来源链接、核验日期 verified_at、适用说明 note。
- 类别纪律（锚定计数，改动须同步 CHANGELOG）：

| 类别 | 条数 | 性质 |
|---|---|---|
| 法定发行条件 | 6 | 硬性门槛（含覆盖倍数阈值 1.0） |
| 禁止情形 | 2 | 第十七条两款，硬性否决 |
| 程序要求 | 2 | 注册制程序/投资者范围；unknown 不阻断初筛 |
| 申报材料要求 | 1 | 证券法第十六条文件清单；unknown 属材料提示 |
| 风险关注 | 4 | statutory=false、threshold=null，仅风险分析依据 |

- 数值阈值白名单：法定且带阈值的条目恰好为 SEC-15-2=1.0 与 CB-222-16=1.5（由 `tests/test_knowledge_base.py` 强制）。
- 覆盖倍数由 Python（finance_calc.py）确定性计算；SEC-15-2 条目标注"可分配利润为独立科目，不得以净利润替代"，`COVERAGE_THRESHOLD` 注释已更新为已核验依据。
- 运行期只读：runner 对知识库做快照哈希 + chmod 锁定；更新须走"提案→官方核验→回归测试→人工批准→版本+1"流程（见 sources.md 与 CHANGELOG.md）。

## 3. 三案例预期判定核对（mini 评估器，规则源自 KB standard 的可执行化）

mini 评估器仅用于测试判定边界，非正式运行组件；正式运行由监管研究员 Agent 依据 KB 逐条判定。

| 条目 | 案例A（华明） | 案例A2（证明缺失） | 案例B（宏远） |
|---|---|---|---|
| SEC-15-1 组织机构 | pass | **unknown**（证明缺失） | unknown（董事缺位提示核实） |
| SEC-15-2 覆盖倍数 | pass（7.67倍） | pass（财务不变） | **fail（0.45倍）** |
| CB-222-14-3 结构/现金流 | pass | pass | unknown（负债率67%、现金流负） |
| SEC-17-1 违约继续状态 | pass | **unknown** | pass（历史逾期15天已结清≠继续状态） |
| SEC-17-2 擅改募资用途 | pass | **unknown** | pass |
| 整体结论 | **通过** | **待核实**（unknown 阻断，不得判通过） | **未通过初筛** |

边界测试另构造了"违约仍处于继续状态"的合成样本，断言 SEC-17-1=fail、整体未通过（与已结清的 pass 严格区分）。

## 4. 审核员权限加固（阶段5补充要求10）

**风险**：审核员 Agent 配置仅禁 Edit/禁 Bash，但 Write 未被禁用——禁用 Edit 不代表 Write 无法覆盖被审报告。

**控制器加固（src/runner.py）**：

1. `new_run` 状态新增 `artifact_hashes`；
2. `step_agent` 产物结构校验通过后立即登记本步产物及 evidence JSON 的 SHA256；
3. `verify_integrity` 新增产物哈希校验：丢失→"产物丢失"，不符→"产物被修改（已完成的 Agent 产物必须不可篡改）"；
4. `_lock_inputs/_unlock_inputs` 把已登记产物纳入运行期只读锁定；
5. 返工兼容：每步开始先移除**本步自身**产物的旧哈希登记（write 第2/3轮重写自己属正常），其余步骤产物（如 write 后的报告对 review 而言）仍严格校验。

**守卫测试（tests/test_runner_control.py 新增 3 项，均为模拟恶意行为，非真实 Agent）**：

- `test_reviewer_write_blocked_by_lock`：审核步直接 Write 覆盖报告 → 被只读锁定拦截（PermissionError），运行照常 DELIVERED，报告原文未变；
- `test_reviewer_chmod_then_overwrite_detected`：审核员先 chmod 644 恢复写权限再覆盖 → 哈希校验发现 → PAUSED 且记录"被修改/不可篡改"，不交付；
- `test_artifact_hashes_recorded_and_resumed`：完成步骤的哈希已登记入 state.json 且文件齐全。

## 5. 真实/mock 区分声明

- 本阶段无任何 Agent 真实调用；mini 评估器与守卫测试中的 MockInvoker 均为本地确定性代码，不是端到端 AI 运行。
- 端到端真实运行（案例A，消耗会员额度）留待阶段6，经人工批准后执行。

## 6. 测试与扫描

- `python3 -m unittest discover tests`：Ran 106 tests，OK（原 90 项全部保持通过；新增 13 项知识库测试 + 3 项控制器守卫测试）。
- 修复记录：首跑 `test_case_a_passes` 失败——mini 评估器对 SEC-17-1 用关键词"继续状态"匹配描述文本，误中 A 案例的否定句"无仍处于继续状态的违约情形"；改为依据结构化 `status` 字段判定，并补"继续状态"边界测试。
- `python3 src/sensitive_scan.py .`：0 命中（知识库仅含公开官方 URL，无密钥类内容）。

## 7. Git 提交

- 独立提交（不 push）：`feat: 监管知识库 v1.0.0 与审核员产物防篡改加固（阶段5，106项测试全过）`
