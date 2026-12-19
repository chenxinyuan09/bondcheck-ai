"""案例A（华明钢铁）端到端真实运行驱动（阶段6）。

真实调用四个 Kimi Code Agent（消耗本机会员额度），不使用 mock/预写产物。

两道人工审批（闸门1 确认开始、闸门2 批准交付）由审批文件交互完成，脚本绝不自动批准：
  1. 运行本脚本；运行到审批闸门会打印审批请求原文并以退出码 3 暂停（断点已保存）；
  2. 人阅读审批请求后，在审批文件（默认项目根目录 gate_approval.txt）写入 yes 或 no；
  3. 再次运行本脚本即断点续跑（已完成步骤不重复执行）。
审批为一次性：读取后立即删除文件，防止一次批准被两道闸门复用。

用法：
  python3 scripts/run_case_a.py                  # 启动或续跑（找最近未完成的案例A运行）
  python3 scripts/run_case_a.py --reset          # 忽略旧运行，强制新建
退出码：0=DELIVERED；1=FAILED/PAUSED 等终态或异常；3=等待人工审批。
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.runner import PROJECT_ROOT as ROOT, RunController  # noqa: E402

COMPANY = ROOT / "data" / "companies" / "huaming_steel.json"
BOND = ROOT / "data" / "bonds" / "huaming_bond.json"
OUTPUTS = ROOT / "outputs"
APPROVAL_FILE = ROOT / "gate_approval.txt"


class GatePending(Exception):
    """人工审批未完成：暂停并等待审批文件。"""


def file_prompter(approval_path=APPROVAL_FILE):
    """文件式人工审批：审批文件不存在或内容无法识别时抛 GatePending（如实暂停）。

    yes→True（批准），no/n→False（拒绝）；读取后删除文件，防止复用。
    """
    def _prompter(message):
        print("\n========== 人工审批闸门（须由人确认，脚本不会自动批准） ==========")
        print(message)
        print(f"确认方式：在 {approval_path} 写入 yes（批准）或 no（拒绝），然后重新运行本脚本。")
        if not Path(approval_path).exists():
            raise GatePending(message)
        ans = Path(approval_path).read_text(encoding="utf-8").strip().lower()
        if ans not in ("yes", "y", "是", "no", "n", "否"):
            raise GatePending(message + f"（审批文件内容无法识别：{ans!r}，请写 yes 或 no）")
        Path(approval_path).unlink()
        print(f"人工审批结果：{ans}（已记录在 run_log.jsonl）")
        return ans in ("yes", "y", "是")
    return _prompter


def find_resumable():
    """找最近一个未完成的案例A运行（断点恢复）。"""
    for p in sorted(OUTPUTS.glob("run-*"), reverse=True):
        st = p / "state.json"
        if not st.exists():
            continue
        s = json.loads(st.read_text(encoding="utf-8"))
        if s.get("company_path", "").endswith("huaming_steel.json") \
                and s.get("status") in ("IN_PROGRESS", "PAUSED"):
            return p
    return None


def run_with_file_gates(ctrl):
    """运行控制器并如实处理人工审批暂停。

    审批文件缺失/无法识别 → GatePending → 记录 gate_pending 事件后返回
    "PENDING_APPROVAL"（断点已保存，状态保持 IN_PROGRESS，绝不自动批准或伪造）。
    """
    try:
        return ctrl.run()
    except GatePending as g:
        ctrl.log("gate_pending", message=str(g)[:120])
        ctrl._save()
        print(f"\n[PENDING_APPROVAL] {g}")
        print("断点已保存。请写入审批文件后重新运行本脚本。")
        return "PENDING_APPROVAL"


def main(argv):
    prompter = file_prompter()
    run_dir = None if "--reset" in argv else find_resumable()
    if run_dir:
        print(f"断点续跑：{run_dir}")
        ctrl = RunController(run_dir, prompter=prompter)
    else:
        print("新建案例A真实运行（输入：华明钢铁 + 华明债券；将消耗会员额度）")
        ctrl = RunController.new_run(COMPANY, BOND, outputs_root=OUTPUTS, prompter=prompter)
        print(f"运行目录：{ctrl.run_dir}")
    status = run_with_file_gates(ctrl)
    if status == "PENDING_APPROVAL":
        return 3
    print(f"\n最终状态：{status}（详见 {ctrl.run_dir}/FINAL_STATUS.md）")
    return 0 if status == "DELIVERED" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
