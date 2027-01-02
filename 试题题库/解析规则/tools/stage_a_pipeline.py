# -*- coding: utf-8 -*-
"""阶段 A 格式化一键流水线（Rules 第二章六项任务的机械改写串联）。

步骤（顺序固定）：
  1. format_stage_a.py    题号 / 圈号 / 选项前缀·分行 / 填空线归一
  2. wrap_bare_letters.py 公式外裸拉丁字母、数字+单位包裹（历史整卷 apply 有误伤，默认仅 dry-run）
  3. fix_spacing_units.py `$` 边界空格 / 独立数字空格 / Tab 还原
  4. pdf2md_verify.py     只读自检：`$` 配对、填空线、圈号、残留 `$$`、行尾空白

边界：本流水线只做阶段 A 机械改写，不写解析、不拆 Q 文件、不改题干文字。
阶段 B 的 callout / 图片归属 / 标签避让闸门不在此列。

用法：
  python stage_a_pipeline.py --dir <试卷文件夹> [--dir <试卷文件夹2> ...] [--apply] [--apply-wrap] [--skip-wrap]
    默认 dry-run（前三步不写回）。
    --apply        放开步骤 1、3 写回（写回前首次备份到各自 backup_* 目录）。
    --apply-wrap   额外放开步骤 2 写回（wrap 整卷 apply 有历史误伤，需先看过 dry-run 清单）。
    --skip-wrap    跳过步骤 2。
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

STEPS = [
    ("format", os.path.join(HERE, "format_stage_a.py"), True),
    ("wrap", os.path.join(HERE, "wrap_bare_letters.py"), False),
    ("fix", os.path.join(HERE, "fix_spacing_units.py"), True),
]


def run(script, dir_args, apply):
    cmd = [PY, script] + dir_args
    if apply:
        cmd.append("--apply")
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def main():
    ap = argparse.ArgumentParser(description="阶段 A 格式化一键流水线")
    ap.add_argument("--dir", action="append", default=[], help="卷目录（可重复，支持绝对路径）")
    ap.add_argument("--apply", action="store_true", help="放开 format / fix 写回")
    ap.add_argument("--apply-wrap", action="store_true", help="额外放开 wrap 写回")
    ap.add_argument("--skip-wrap", action="store_true", help="跳过 wrap")
    args = ap.parse_args()

    if not args.dir:
        ap.print_help()
        print("\n请用 --dir <试卷文件夹> 指定要处理的卷（可重复）。")
        return 2

    dir_args = []
    for d in args.dir:
        dir_args += ["--dir", d]

    codes = {}
    for name, script, safe in STEPS:
        if name == "wrap" and args.skip_wrap:
            print("--- skip wrap ---")
            continue
        apply = args.apply if safe else (args.apply and args.apply_wrap)
        print("--- %s (%s) ---" % (name, "APPLY" if apply else "DRY-RUN"))
        code, out, err = run(script, dir_args, apply)
        if out:
            print(out)
        if err:
            print(err)
        codes[name] = code

    # 只读自检（源卷 MD，glob 放宽到 *.md；阶段 A 卷夹一般无 Q 文件）
    print("--- verify (read-only) ---")
    code, out, err = run(
        os.path.join(HERE, "pdf2md", "pdf2md_verify.py"),
        dir_args + ["--glob", "*.md"],
        False,
    )
    if out:
        print(out)
    if err:
        print(err)
    codes["verify"] = code

    print("=== pipeline exit codes ===", codes)
    return 0 if all(c == 0 for c in codes.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
