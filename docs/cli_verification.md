# 阶段0 CLI 调用能力验证记录

- 验证日期：2026-12-18 21:21（CST）
- 验证人：Kimi Code（主会话执行）
- 环境：macOS，kimi CLI 2.10.1，Python 3.13.5
- 目的：在开发 runner 之前，用真实命令验证 Kimi Code CLI 的无头调用能力、项目级自定义 Agent 发现机制与输出格式，为 `src/runner.py` 的 subprocess 调用方式提供事实依据。

## 结论（TL;DR）

| 验证项 | 结果 |
|---|---|
| `kimi -p "<提示词>"` 无头执行 | ✅ 通过（退出码 0，stdout 输出最终回复，耗时约 6 秒） |
| 项目级自定义 Agent 发现（`.kimi-code/agents/*.md`） | ✅ 通过（临时 Agent `smoke-test` 被发现并调用，其系统提示词真实生效） |
| `--agent <name>` 选择 Agent | ✅ 可用，但**本机 2.10.1 需用等号形式 `--agent=<name>`**（见下方"语法发现"） |
| `--output-format stream-json` 结构化输出 | ✅ 通过（stdout 每行为独立 JSON，含 `system.version` / `assistant` / `session.resume_hint`） |
| 负例：不存在的 Agent 名 | ✅ 按预期失败（退出码 1，并列出全部可用 Agent，证明发现机制真实） |

## 语法发现（重要，runner 必须遵守）

官方文档示例为 `kimi -p --agent reviewer "任务..."`，但在本机 2.10.1 上**空格形式会被 commander 解析为子命令而报错**：

```text
$ kimi -p --agent smoke-test "请进行自我介绍"
unknown command 'smoke-test'. See 'kimi --help'.        # 退出码 1

$ kimi -p --agent coder "只回复两个字：OK"
unknown command 'coder'. See 'kimi --help'.              # 退出码 1
```

实测**可用写法**（prompt 紧跟 `-p`，`--agent` 用等号）：

```bash
kimi -p "<任务提示词>" --agent=<agent名> --output-format stream-json
```

## 详细测试记录

### 测试1：基础无头模式

```bash
$ time kimi -p "只回复两个字：正常" 1>out.txt 2>err.txt; echo EXIT=$?
EXIT=0
real  0m6.165s
$ cat out.txt
• 正常
$ tail -2 err.txt
To resume this session: kimi -r session_1f5691fd-38d0-417d-a7e6-7792690f9aac
```

- 最终回复在 **stdout**（每段以 `• ` 前缀），思考过程与 session 恢复提示在 **stderr**，可直接重定向留痕。
- 每次运行自动保存会话，stderr 尾部给出 `session_id`，可用于 `kimi -r <id>` 续接。

### 测试2：项目级自定义 Agent 的发现与调用

临时创建 `.kimi-code/agents/smoke-test.md`（frontmatter：`name: smoke-test`、`tools: []`、`subagents: []`；正文要求无论收到什么都只回复 `SMOKE_OK`）：

```bash
$ kimi -p "只回复：好" --agent=smoke-test; echo EXIT=$?
EXIT=0
• SMOKE_OK        # Agent 系统提示词生效，覆盖了用户指令
```

- 证明：项目根目录 `.kimi-code/agents/` 下的自定义 Agent 会被自动发现，并可通过 `--agent=<name>` 在无头模式中作为**主 Agent** 真实运行。
- 验证完成后已按计划在**测试5结束后删除**该临时文件（四个正式 Agent 在开发阶段6定义）。

### 测试3：`--output-format stream-json` 结构化输出

```bash
$ kimi -p "只回复：好" --agent=smoke-test --output-format stream-json 1>out.txt 2>err.txt; echo EXIT=$?
EXIT=0
$ python3 -c "解析 out.txt 每行 JSON"
JSON行数: 3
字段类型: ['system.version', 'assistant', 'session.resume_hint']
含resume_hint: True
```

- stdout 每行是独立 JSON 对象，可被 runner 用标准库 `json` 逐行解析，提取最终回复与 `session_id`。

### 测试4：负例（不存在的 Agent 名）

```bash
$ kimi -p "测试" --agent=no-such-agent 1>out.txt 2>err.txt; echo EXIT=$?
EXIT=1
$ cat err.txt
error: failed to run prompt: Unknown agent profile: "no-such-agent". Available profiles: plan, agent, coder, explore, smoke-test
```

- 退出码非 0 且错误信息**列出了当时所有可用 Agent**（含我们的自定义 `smoke-test`），runner 可据此判断调用失败并触发重试/手动回退。

## 对 runner 设计的约束（写入开发结论）

1. 调用形式固定为：`kimi -p "<任务提示词>" --agent=<角色名> --output-format stream-json`，cwd 固定为项目根目录。
2. 以退出码判定成败（0=成功，非 0=失败），失败重试一次后进入手动回退流程。
3. stdout（JSON 事件流）与 stderr（思考/恢复提示）分别落盘到 `outputs/<run_id>/logs_raw/`；提交入库的只有 `evidence/` 中的脱敏摘要（脱敏扫描在后续阶段实现）。
4. 每个 Agent 步骤的 `session_id` 从 JSON 事件流中提取，记入 `run_log.jsonl` 作为可公开的运行证据。
5. 官方文档相关页面：`https://www.kimi.com/code/docs/en/kimi-code-cli/reference/kimi-command.html`、`https://www.kimi.com/code/docs/en/kimi-code-cli/customization/agents.html`（语法差异已如实记录于此，运行时以本机实测为准）。
