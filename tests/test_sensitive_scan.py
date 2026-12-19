"""sensitive_scan 单元测试：脱敏扫描（邮箱/手机号/身份证/密钥/令牌）。"""

import tempfile
import unittest
from pathlib import Path

from src import sensitive_scan as ss


class TestScanText(unittest.TestCase):
    def test_detects_all_kinds(self):
        text = "\n".join([
            "联系人 zhangsan@example.com",
            "电话 13812345678",
            "身份证 110101199001011234",
            "密钥 sk-abcdefghijklmnopqrstuvwxyz123",
            "AWS AKIAIOSFODNN7EXAMPLE1",
            "令牌 ghp_abcdefghij0123456789abcdefghij0123",
            "头部 Bearer abcdef0123456789abcdef0123456789",
            "私钥 -----BEGIN RSA PRIVATE KEY-----",
        ])
        kinds = {f["kind"] for f in ss.scan_text(text)}
        self.assertEqual(kinds, {"邮箱", "手机号", "身份证号", "API密钥(sk-)", "AWS访问密钥(AKIA)",
                                 "GitHub令牌(ghp_)", "Bearer令牌", "私钥块"})

    def test_clean_text(self):
        self.assertEqual(ss.scan_text("华明钢铁 覆盖倍数 7.67 倍，发行总额 150000 万元。"), [])

    def test_line_number(self):
        findings = ss.scan_text("第一行\n第二行 zhangsan@example.com")
        self.assertEqual(findings[0]["line"], 2)


class TestScanDir(unittest.TestCase):
    def test_scan_dir_finds_bad_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "clean.md").write_text("正常内容 150000 万元", encoding="utf-8")
            Path(tmp, "bad.md").write_text("邮箱 someone@foo.com", encoding="utf-8")
            findings = ss.scan_path(tmp)
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0]["source"].endswith("bad.md"))

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp, "ok.txt")
            clean.write_text("干净内容", encoding="utf-8")
            self.assertEqual(ss.main(["x", str(clean)]), 0)
            bad = Path(tmp, "bad.txt")
            bad.write_text("sk-abcdefghijklmnopqrstuvwxyz123", encoding="utf-8")
            self.assertEqual(ss.main(["x", str(bad)]), 1)
            self.assertEqual(ss.main(["x"]), 2)


if __name__ == "__main__":
    unittest.main()
