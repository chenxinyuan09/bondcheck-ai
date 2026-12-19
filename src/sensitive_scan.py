"""脱敏扫描：检测邮箱、手机号、身份证号、常见密钥/令牌模式。

用法：python3 src/sensitive_scan.py <目录或文件>
退出码：0=未发现；1=发现敏感模式；2=用法错误。
"""

import re
import sys
from pathlib import Path

PATTERNS = [
    ("私钥块", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("API密钥(sk-)", re.compile(r"sk-[A-Za-z0-9]{16,}")),
    ("AWS访问密钥(AKIA)", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub令牌(ghp_)", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("Bearer令牌", re.compile(r"Bearer\s+[A-Za-z0-9._\-]{20,}")),
    ("邮箱", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("手机号", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("身份证号", re.compile(r"(?<!\d)\d{17}[\dXx]")),
]

TEXT_SUFFIXES = {".md", ".json", ".jsonl", ".txt", ".csv", ".log", ".yaml", ".yml", ".toml"}


def scan_text(text, source="<text>"):
    findings = []
    for kind, pattern in PATTERNS:
        for m in pattern.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            findings.append({"source": source, "kind": kind, "line": line_no, "match": m.group(0)[:60]})
    return findings


def scan_path(path):
    """扫描文件或目录（目录递归，跳过非文本后缀与 .git）。"""
    path = Path(path)
    findings = []
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*")
                                                 if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES
                                                 and ".git" not in p.parts)
    for f in files:
        try:
            findings.extend(scan_text(f.read_text(encoding="utf-8", errors="ignore"), str(f)))
        except OSError:
            continue
    return findings


def main(argv):
    if len(argv) != 2:
        print("用法：python3 src/sensitive_scan.py <目录或文件>", file=sys.stderr)
        return 2
    findings = scan_path(argv[1])
    if findings:
        print(f"发现 {len(findings)} 处疑似敏感信息：")
        for f in findings:
            print(f"  [{f['kind']}] {f['source']} 第{f['line']}行: {f['match']}")
        return 1
    print("未发现疑似敏感信息。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
