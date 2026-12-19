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

## 快速开始（开发完成后可用）

```bash
python3 -m unittest discover tests -v     # 运行单元/控制测试
python3 src/runner.py                     # 启动评估流程（交互式中文菜单）
```

完整文件说明与运行手册随开发进度在后续版本补充；开发计划见 [task.md](task.md)，CLI 能力验证见 [docs/cli_verification.md](docs/cli_verification.md)。

## 当前进度

- [x] 开发计划获批并落盘（task.md）
- [x] 阶段0：CLI 无头调用能力冒烟测试（docs/cli_verification.md）
- [x] 项目骨架初始化
- [x] 阶段1：财务计算与输入校验（finance_calc.py / validator.py，53 项单元测试全过，见 docs/phase1_record.md）
- [x] 阶段2：模拟企业数据（案例A 达标 / A2 证明缺失 / B 风险案例，手工复核一致，见 docs/phase2_record.md 与 docs/case_design.md）
- [x] 阶段3：运行控制器（runner.py 状态机/CLI 调用/审批/断点恢复 + 证据校验 + 脱敏扫描，80 项测试全过，见 docs/phase3_record.md；控制器测试用 mock 调用器，非真实端到端 AI 运行）
- [x] 阶段4：四 Agent 定义（.kimi-code/agents/）+ 项目级 Skills×2 + AGENTS.md 契约 + prompts/ 模板（runner 改为模板加载，90 项测试全过；4/4 Agent 真实可发现，见 docs/phase4_record.md）
- [x] 阶段5：监管知识库 v1.0.0（《证券法》+《公司债券发行与交易管理办法》222号令，2026-12-19 经官方渠道逐字核验，15 条含类别/阈值/出处纪律；审核员产物防篡改加固——产物哈希登记+运行期只读，106 项测试全过，见 docs/phase5_record.md、knowledge/sources.md）
- [ ] 阶段6+：工作流程图、数据格式文档定稿、端到端真实运行（见 task.md 分阶段计划）

## 公开仓库纪律

- 不提交任何密钥、凭证或个人敏感信息；
- 运行产生的原始日志仅存本地 `outputs/<run_id>/logs_raw/`（已被 .gitignore 排除），入库的是脱敏后的 `evidence/`；
- 所有企业数据均为明确标注的虚构模拟数据；
- 仅本地提交，不自动推送 GitHub。
