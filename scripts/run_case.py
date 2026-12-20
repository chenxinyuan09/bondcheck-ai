"""通用案例端到端真实运行驱动（阶段7起；案例A驱动见 scripts/run_case_a.py）。

复用 scripts/run_case_a.py 已验证的人工审批机制（file_prompter /
run_with_file_gates / GatePending），仅参数化企业与债券输入，不重写核心逻辑。

用法（消耗本机 Kimi Code 会员额度，两道人工审批须人写入 gate_approval.txt）：
  python3 scripts/run_case.py hongyuan_textile.json hongyuan_bond.json
  python3 scripts/run_case.py huaming_steel_missing_evidence.json huaming_bond.json
  python3 scripts/run_case.py <企业文件> <债券文件> --reset   # 忽略旧运行新建

退出码：0=DELIVERED；1=FAILED/PAUSED 等终态或异常；3=等待人工审批。
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.run_case_a import APPROVAL_FILE, GatePending, file_prompter, run_with_file_gates  # noqa: E402
from src.runner import PROJECT_ROOT as ROOT, RunController  # noqa: E402


def find_resumable(outputs_dir, company_file, bond_file):
    """找最近一个未完成的指定案例运行（断点恢复）。

    必须同时匹配企业文件与债券文件——同一企业不同发行方案不得错误复用运行结果。
    """
    outputs_dir = Path(outputs_dir)
    if not outputs_dir.exists():
        return None
    for p in sorted(outputs_dir.glob("run-*"), reverse=True):
        st = p / "state.json"
        if not st.exists():
            continue
        s = json.loads(st.read_text(encoding="utf-8"))
        if s.get("company_path", "").endswith(str(company_file)) \
                and s.get("bond_path", "").endswith(str(bond_file)) \
                and s.get("status") in ("IN_PROGRESS", "PAUSED"):
            return p
    return None


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        print("用法: python3 scripts/run_case.py <企业文件名> <债券文件名> [--reset]")
        return 2
    company_file, bond_file = args
    company = ROOT / "data" / "companies" / company_file
    bond = ROOT / "data" / "bonds" / bond_file
    for p in (company, bond):
        if not p.exists():
            print(f"输入文件不存在：{p}")
            return 2
    prompter = file_prompter(APPROVAL_FILE)
    run_dir = None if "--reset" in argv else find_resumable(ROOT / "outputs", company_file, bond_file)
    if run_dir:
        print(f"断点续跑：{run_dir}")
        ctrl = RunController(run_dir, prompter=prompter)
    else:
        print(f"新建真实运行（{company_file} + {bond_file}；将消耗会员额度）")
        ctrl = RunController.new_run(company, bond, outputs_root=ROOT / "outputs", prompter=prompter)
        print(f"运行目录：{ctrl.run_dir}")
    status = run_with_file_gates(ctrl)
    if status == "PENDING_APPROVAL":
        return 3
    print(f"\n最终状态：{status}（详见 {ctrl.run_dir}/FINAL_STATUS.md）")
    return 0 if status == "DELIVERED" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
