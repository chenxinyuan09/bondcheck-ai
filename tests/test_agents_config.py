"""阶段4接口一致性静态测试：Agent 定义 / Skills / prompts 模板 / AGENTS.md / runner 的一致性。

纯静态检查（解析 markdown frontmatter 与文本），不调用任何真实 AI，零额度消耗。
真实调用验证见 docs/phase4_record.md（与 mock 测试严格区分）。
"""

import unittest
from pathlib import Path

from src import evidence_check as ec
from src import runner

ROOT = Path(__file__).resolve().parent.parent

AGENT_FILES = {
    "bond-financial-analyst": "bond-financial-analyst.md",
    "bond-regulatory-researcher": "bond-regulatory-researcher.md",
    "bond-report-writer": "bond-report-writer.md",
    "bond-independent-reviewer": "bond-independent-reviewer.md",
}
ALLOWED_TOOLS = {"Read", "Grep", "Glob", "Write", "WebSearch", "FetchURL"}
FORBIDDEN_TOOLS = {"Bash", "Edit", "Agent", "AgentSwarm"}


def parse_agent(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---"), f"{path} 缺少 frontmatter"
    end = text.index("\n---", 3)
    fm, current_key = {}, None
    for line in text[3:end].strip().splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            if not isinstance(fm.get(current_key), list):
                fm[current_key] = []
            fm[current_key].append(stripped[2:].strip())
        elif ":" in line:
            key, _, value = line.partition(":")
            current_key = key.strip()
            value = value.strip()
            fm[current_key] = [] if value == "[]" else value
    return fm, text[end + 4:]


def parse_skill(path):
    text = path.read_text(encoding="utf-8")
    end = text.index("\n---", 3)
    fm = {}
    for line in text[3:end].strip().splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            fm[key.strip()] = value.strip()
    return fm, text[end + 4:]


class TestAgentDefinitions(unittest.TestCase):
    def test_four_agents_match_runner_registry(self):
        agent_dir = ROOT / ".kimi-code" / "agents"
        on_disk = {p.name for p in agent_dir.glob("*.md")}
        self.assertEqual(on_disk, set(AGENT_FILES.values()))
        self.assertEqual(set(runner.AGENTS.values()), set(AGENT_FILES))

    def test_frontmatter_contract(self):
        for name, filename in AGENT_FILES.items():
            fm, body = parse_agent(ROOT / ".kimi-code" / "agents" / filename)
            with self.subTest(agent=name):
                self.assertEqual(fm.get("name"), name)
                self.assertTrue(fm.get("description"), "description 必填")
                for key, value in fm.items():
                    if isinstance(value, str) and value.startswith(("'", '"')) is False:
                        self.assertNotIn(": ", value,
                                         f"{key} 含未加引号的 ASCII 冒号会破坏 YAML frontmatter")
                tools = set(fm.get("tools", []))
                self.assertTrue(tools, "tools 白名单必填")
                self.assertTrue(tools <= ALLOWED_TOOLS, f"越权工具: {tools - ALLOWED_TOOLS}")
                self.assertFalse(tools & FORBIDDEN_TOOLS)
                self.assertEqual(fm.get("subagents"), [])

    def test_researcher_has_web_tools_only_researcher(self):
        fm, _ = parse_agent(ROOT / ".kimi-code" / "agents" / "bond-regulatory-researcher.md")
        self.assertIn("WebSearch", fm["tools"])
        self.assertIn("FetchURL", fm["tools"])
        for name, filename in AGENT_FILES.items():
            if name == "bond-regulatory-researcher":
                continue
            fm2, _ = parse_agent(ROOT / ".kimi-code" / "agents" / filename)
            self.assertNotIn("WebSearch", fm2["tools"], name)

    def test_body_declares_io_and_skills(self):
        cases = {
            "bond-financial-analyst.md": ["analysis/01_financial_analysis.md", "bond-financial-calc"],
            "bond-regulatory-researcher.md": ["02_regulatory_checklist.md", "02_checks.json",
                                              "bond-regulatory-kb", "unknown"],
            "bond-report-writer.md": ["report/03_draft_report.md", "初步筛查", "bond-financial-calc"],
            "bond-independent-reviewer.md": ["VERDICT: PASS", "VERDICT: REVISE",
                                             "bond-financial-calc", "bond-regulatory-kb"],
        }
        for filename, tokens in cases.items():
            _, body = parse_agent(ROOT / ".kimi-code" / "agents" / filename)
            for token in tokens:
                with self.subTest(file=filename, token=token):
                    self.assertIn(token, body)

    def test_required_sections_match_evidence_check(self):
        _, body = parse_agent(ROOT / ".kimi-code" / "agents" / "bond-financial-analyst.md")
        for section in ec.REQUIRED_SECTIONS["analyze"]:
            self.assertIn(section, body)
        _, body = parse_agent(ROOT / ".kimi-code" / "agents" / "bond-report-writer.md")
        for section in ec.REQUIRED_SECTIONS["write"]:
            self.assertIn(section, body)


class TestSkills(unittest.TestCase):
    def test_two_skills_discoverable_format(self):
        for name in ("bond-financial-calc", "bond-regulatory-kb"):
            path = ROOT / ".kimi-code" / "skills" / name / "SKILL.md"
            with self.subTest(skill=name):
                self.assertTrue(path.exists())
                fm, body = parse_skill(path)
                self.assertEqual(fm.get("name"), name)
                self.assertTrue(fm.get("description"))
                self.assertGreater(len(body), 500, "技能内容不得为空壳")

    def test_skill_content_covers_schema_and_discipline(self):
        _, body = parse_skill(ROOT / ".kimi-code" / "skills" / "bond-regulatory-kb" / "SKILL.md")
        for token in ("version", "official_url", "unknown", "严禁编造"):
            self.assertIn(token, body)


class TestPromptTemplates(unittest.TestCase):
    def test_templates_exist_with_placeholders(self):
        checks = {
            "step1_analyze.md": ["{company_path}", "{run_dir}/analysis/01_financial_analysis.md", "{sections_analyze}"],
            "step2_check.md": ["{company_path}", "02_regulatory_checklist.md", "02_checks.json", "unknown"],
            "step3_write.md": ["{run_dir}/report/03_draft_report.md", "{sections_write}", "初步筛查"],
            "step4_review.md": ["VERDICT: PASS", "VERDICT: REVISE", "04_review_round{round}.md"],
        }
        for filename, tokens in checks.items():
            text = (ROOT / "prompts" / filename).read_text(encoding="utf-8")
            for token in tokens:
                with self.subTest(file=filename, token=token):
                    self.assertIn(token, text)

    def test_no_unresolved_placeholders_after_format(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = runner.RunController.__new__(runner.RunController)
            ctrl.run_dir = Path(tmp)
            ctrl.state = {"company_path": "c.json", "round": 1}
            for step in ("analyze", "check", "write", "review"):
                prompt = ctrl._build_prompt(step)
                self.assertNotIn("{", prompt, step)
                self.assertNotIn("}", prompt, step)


class TestAgentsMd(unittest.TestCase):
    def test_agents_md_contract(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for name in AGENT_FILES:
            self.assertIn(name, text)
        for token in ("VERDICT: PASS", "pass/fail/unknown", "质量审核通过 ≠ 发行条件满足",
                      "analysis/01_financial_analysis.md", "02_checks.json",
                      "report/03_draft_report.md", "04_review_round"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
