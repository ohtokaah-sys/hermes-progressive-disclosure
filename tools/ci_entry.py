#!/usr/bin/env python3
"""本仓检查的单入口：跑与 `make ci` **同一套**四步（纯 Python，跨平台）。

为什么要有它：`Makefile` 是 POSIX shell 语法，Windows 上没有 make 就跑不动；
而这四步本来全是 Python 进程。收进一个 stdlib 脚本后，任何平台（bash / PowerShell / cmd）
都是同一条命令、同一套判定、同一个退出码，不需要额外装包：

    python3 tools/ci_entry.py                  # 文本模式：逐条跑，末行 SUMMARY pass=… fail=… skip=… of N checks
    python3 tools/ci_entry.py --json           # 机读模式：stdout 只有一个 JSON 对象（可直接 json.loads），
                                               # 同一行摘要走 stderr；2>&1 合并后末行仍是那句话
    python3 tools/ci_entry.py --only test      # 只跑指定步（逗号分隔，仍按 ci 顺序）；没选的步记 skip
    python3 tools/ci_entry.py --list           # 列出可跑的步名

输出契约（迭代9，三仓一致，改它=改口径）：
  * `--json` 的 `status` **只允许**小写 `"pass" | "fail" | "skip"`。出现集合外的值（含 `"PASS"`）
    ⇒ 进程非 0（2），stderr 明确报「非法 status」，且不再往 stdout 吐半截 JSON。
  * `--only <names>`：没选的步记 `skip`（**不是** pass），JSON 顶层带 `"partial": true`；
    `rc` 只由 fail 决定 —— skip 是「没跑」，不导致非 0。四种合法步名见 `--list`。

步序与 `make ci` 逐字一致（顺序即判据：先核对文档锚点，再核对发布表，再真跑单测，最后比基线）。
每一子进程用 `sys.executable`（不写死 `python3`，Windows 上没有这个名字）、
路径一律 `pathlib`（不拼 POSIX 字符串）、临时文件一个不建（本入口不需要 mktemp）。

退出码：0=没有红（skip 只记账，不当作红）；1=有红；2=入口自身前置失败
（未知步名 / 仓根不像仓根 / 输出层校验出非法 status）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
TIMEOUT_S = 900
DETAIL_MAX = 300

# 步名 → 传给 Python 的参数元组。顺序必须与 Makefile 里 `ci` 的顺序一致。
STEPS = (
    ("citations", ("tools/check_citations.py",)),
    ("release-files", ("tools/check_release_files.py",)),
    ("test", ("-m", "unittest", "discover", "-s", "tests", "-v")),
    ("baseline-check", ("tools/gen_quality_baseline.py", "--check")),
)

# status 的合法取值：只许小写。顺序固定，summarize 按它记账。
LEGAL_STATUS = ("pass", "fail", "skip")
PASS, FAIL, SKIP = LEGAL_STATUS

# 文本模式写 stdout；--json 模式下人话改走 stderr（stdout 只留 JSON）
STREAM = sys.stdout


def say(text: str = "") -> None:
    """往当前人话流写一行并立刻 flush（子进程输出与摘要保持先后可读）。"""
    print(text, file=STREAM)
    STREAM.flush()


def argv_for(step_args: tuple) -> list[str]:
    """步参数 → 完整命令行（解释器一律 sys.executable）。"""
    return [PY, *step_args]


def missing_script(step_args: tuple) -> str | None:
    """步里第一项是仓内脚本时，检查它在不在（`-m …` 这类解释器自带的步不算）。

    缺脚本判 FAIL 而不是 SKIP：脚本没了等于这一步没判定过，不能算通过，也不能假装「不适用」。
    """
    head = step_args[0]
    if head.startswith("-"):
        return None
    if (ROOT / head).is_file():
        return None
    return head


def tail_lines(text: str, keep: int = 2) -> str:
    """取输出里最后 keep 条非空行做 detail（整段进 JSON 太长，也藏不住关键行）。"""
    rows = [ln.strip() for ln in (text or "").replace("\r", "").split("\n") if ln.strip()]
    return " | ".join(rows[-keep:])[:DETAIL_MAX]


def run_cmd(argv: list[str]) -> tuple[str, str]:
    """跑一条子进程命令：现场回显 → 返回 (pass/fail, detail 摘要)。"""
    try:
        proc = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return FAIL, f"超时（>{TIMEOUT_S}s）"
    except OSError as exc:
        return FAIL, f"无法启动：{exc}"
    for blob in (proc.stdout, proc.stderr):
        if blob:
            say(blob.rstrip("\n"))
    status = PASS if proc.returncode == 0 else FAIL
    detail = tail_lines(proc.stdout + "\n" + proc.stderr) or f"rc={proc.returncode}"
    return status, f"rc={proc.returncode} {detail}".strip()


def run_step(name: str, step_args: tuple) -> dict:
    """跑一步：回显标题 → 前置检查 → 子进程 → 一条 pass/fail 结论行。"""
    say(f"== {name} ==")
    absent = missing_script(step_args)
    if absent is not None:
        say(f"{name}: {FAIL} 缺仓内脚本 {absent}")
        return {"name": name, "status": FAIL, "detail": f"缺仓内脚本 {absent}"}
    status, detail = run_cmd(argv_for(step_args))
    say(f"{name}: {status}")
    return {"name": name, "status": status, "detail": detail}


def skip_row(name: str) -> dict:
    """--only 没点的步：记 skip（不是 pass），理由写清楚，rc 不受它影响。"""
    return {"name": name, "status": SKIP, "detail": "未跑（--only 未包含）"}


def run_or_skip(name: str, step_args: tuple, wanted: set[str]) -> dict:
    """选中就跑，没选就记一行 skip —— 文本模式同样要看见这一步「没跑」，不是悄悄消失。"""
    if name in wanted:
        return run_step(name, step_args)
    row = skip_row(name)
    say(f"{name}: {row['status']} {row['detail']}")
    return row


def summarize(results: list[dict]) -> dict:
    """按 LEGAL_STATUS 记账；skip 单列：没跑既不算通过，也不该混进 fail。"""
    rows = [row["status"] for row in results]
    counted = {status: rows.count(status) for status in LEGAL_STATUS}
    return {"pass": counted[PASS], "fail": counted[FAIL],
            "skip": counted[SKIP], "total": len(results)}


def summary_line(summary: dict) -> str:
    """末行摘要：文本模式走 stdout，--json 模式走 stderr，位置不变（合并输出后仍是末行）。"""
    return (f"SUMMARY pass={summary['pass']} fail={summary['fail']} "
            f"skip={summary['skip']} of {summary['total']} checks")


def return_code(summary: dict) -> int:
    """只由 fail 决定：有红 → 1；skip 是「没跑」不是「没通过」，不导致非 0；否则 0。"""
    return 1 if summary["fail"] else 0


def illegal_statuses(results: list[dict]) -> list[str]:
    """输出层自检：status 必须在 LEGAL_STATUS 里，集合外的值（含大写 `PASS`）一律算非法。"""
    return [f"{row.get('name')}={row.get('status')!r}" for row in results
            if row.get("status") not in LEGAL_STATUS]


def select_steps(only: str | None) -> list[tuple] | None:
    """按 --only 过滤（保持 STEPS 顺序）；步名不认识返回 None，让 main 报 2。"""
    if not only:
        return list(STEPS)
    wanted = [part.strip() for part in only.split(",") if part.strip()]
    known = {name for name, _ in STEPS}
    unknown = [name for name in wanted if name not in known]
    if unknown:
        say(f"FAIL 未知步名 {unknown}；可选：{sorted(known)}")
        return None
    return [step for step in STEPS if step[0] in wanted]


def emit(results: list[dict], summary: dict, as_json: bool, partial: bool) -> int:
    """输出层：先校验 status 取值（非法 → 报错 + 非 0），再吐 JSON 或人话摘要。"""
    bad = illegal_statuses(results)
    if bad:
        print(f"FAIL 非法 status：{bad}；只允许 {list(LEGAL_STATUS)}（小写）", file=sys.stderr)
        return 2
    rc = return_code(summary)
    if as_json:
        blob = {"checks": results, "summary": summary, "rc": rc, "partial": partial}
        print(json.dumps(blob, ensure_ascii=False))
        print(summary_line(summary), file=sys.stderr)
        return rc
    say(summary_line(summary))
    return rc


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="本仓检查单入口（与 make ci 同一套四步）")
    ap.add_argument("--json", action="store_true",
                    help="机读输出：stdout 只有一个 JSON 对象，摘要行改走 stderr；"
                         "status 只允许小写 pass/fail/skip，集合外的值 ⇒ 非 0 且 stderr 报「非法 status」")
    ap.add_argument("--only", default=None,
                    help="只跑指定的步（逗号分隔，仍按 ci 顺序）；没选的步记 skip 并在 JSON 带 partial:true，"
                         "rc 只由 fail 决定（skip 不导致非 0）")
    ap.add_argument("--list", action="store_true", help="只列出步名")
    return ap.parse_args()


def main() -> int:
    global STREAM
    args = parse_args()
    if args.json:
        STREAM = sys.stderr  # 人话一律走 stderr，stdout 只留 JSON（含报错路径）
    if args.list:
        for name, step_args in STEPS:
            say(f"{name:16} {' '.join(step_args)}")
        return 0
    steps = select_steps(args.only)
    if steps is None:
        return 2
    if not (ROOT / "tools").is_dir():
        say(f"FAIL 仓根不像仓根：{ROOT} 下没有 tools/")
        return 2
    if not args.json:
        say(f"ROOT {ROOT} | python {sys.version.split()[0]}")
    wanted = {name for name, _ in steps}
    results = [run_or_skip(name, step_args, wanted) for name, step_args in STEPS]
    summary = summarize(results)
    return emit(results, summary, args.json, partial=summary["skip"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
