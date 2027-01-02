# -*- coding: utf-8 -*-
"""幂等修复数学卷 Q 文件的 callout/排版机械问题（只改格式标记/空格，不增删题干文字）：
1) 四段标签去加粗：`**【答案】**`/`**【考点】**`/`**【解析】**`/`**【易错点】**` → 【答案】…（Rules 3.2 标签一律不加粗）；
2) 行尾空白：每行 rstrip（callout 空段 `> ` 还原为 `>`）；
3) 残留块公式 `$$...$$` → 单 `$...$`（整行匹配，避免误伤行内成对公式）；
4) 填空线两侧补空格（Rules 2.3）：`___` 后接标点补一个空格，`(`/`（` 与 `___` 间补空格。

跳过：frontmatter、图片行、含 [[ 的双链行。
用法：
  python fix_callout_format.py --dir <试卷文件夹> [--dir <试卷文件夹2> ...] [--apply]
默认 dry-run；加 --apply 写回（首次备份到 backup_callout/<卷名>/）。
幂等：apply 后再次 dry-run 必须 changed_files=0。
"""
import os, re, glob, shutil, argparse, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "初中数学")
BAK = os.path.join(HERE, "backup_callout")

TAGS = ("答案", "考点", "解析", "易错点")
# 四标签加粗：**【答案】** 等
RE_TAG = re.compile(r"\*\*【(%s)】\*\*" % "|".join(TAGS))
# 整行块公式：> $$-3 < x+2 < 3$$
RE_DOLLAR = re.compile(r"^(\s*>\s*)\$\$(.*?)\$\$\s*$")
# 填空线后标点：___. / ___， / ___； / ___）
RE_BLANK_AFTER = re.compile(r"___([；;。，,.!！?？)）])")
# 填空线前括号：（___ / (___
RE_BLANK_BEFORE = re.compile(r"([（(])___")

PUNCT = "；;。，,.!！?？)）"


def fix_line(line, in_fm):
    raw = line
    if in_fm:
        return line, False
    # 1) 标签去加粗：无条件执行（标签行常含 [[ 双链，不能被下方保护逻辑跳过）
    line = RE_TAG.sub(r"【\1】", line)
    if "![" in line or "[[" in line:
        return line, (line != raw)
    # 3) 块公式 $$...$$ -> $...$
    line = RE_DOLLAR.sub(r"\1$\2$", line)
    # 4) 填空线两侧空格
    line = RE_BLANK_AFTER.sub(r"___ \1", line)
    line = RE_BLANK_BEFORE.sub(r"\1 ___", line)
    # 2) 行尾空白（保留换行符）
    if line.endswith("\n"):
        line = line[:-1].rstrip() + "\n"
    elif line.endswith("\r\n"):
        line = line[:-2].rstrip() + "\r\n"
    else:
        line = line.rstrip()
    return line, (line != raw)


def resolve_targets(args):
    out = []
    for d in args.dir:
        out.append(d if os.path.isabs(d) else os.path.join(BASE, d))
    return out


def main():
    ap = argparse.ArgumentParser(description="幂等修复 callout 标签加粗/行尾空白/$$/填空线")
    ap.add_argument("--apply", action="store_true", help="写回（默认仅 dry-run）")
    ap.add_argument("--dir", action="append", default=[],
                    help="卷目录（可重复）；绝对路径或相对初中数学根的卷名")
    args = ap.parse_args()
    apply = args.apply
    targets = resolve_targets(args)
    if not targets:
        ap.print_help()
        print("\n请用 --dir <试卷文件夹> 指定要处理的卷（可重复）；默认仅 dry-run，加 --apply 才写回。")
        return 2

    total_files = total_lines = 0
    samples = []
    for d in targets:
        v = os.path.basename(d.rstrip(os.sep))
        if not os.path.isdir(d):
            print("!! 跳过不存在目录：" + d)
            continue
        # 只处理 Q 文件，不碰源卷底稿 MD
        for fn in sorted(glob.glob(os.path.join(d, "*-Q*.md"))):
            with open(fn, encoding="utf-8") as f:
                lines = f.read().splitlines(keepends=True)
            in_fm = False
            changed = 0
            out = []
            for i, line in enumerate(lines):
                s = line.strip()
                if i == 0 and s == "---":
                    in_fm = True
                elif in_fm and s == "---":
                    in_fm = False
                new, ch = fix_line(line, in_fm)
                if ch:
                    changed += 1
                    samples.append((os.path.basename(fn), i + 1,
                                    line.rstrip()[:110], new.rstrip()[:110]))
                out.append(new)
            if changed:
                total_files += 1
                total_lines += changed
                if apply:
                    bdir = os.path.join(BAK, v)
                    os.makedirs(bdir, exist_ok=True)
                    bpath = os.path.join(bdir, os.path.basename(fn))
                    if not os.path.exists(bpath):
                        shutil.copy2(fn, bpath)
                    with open(fn, "w", encoding="utf-8", newline="") as f:
                        f.writelines(out)
    mode = "APPLY" if apply else "DRY-RUN"
    print("=== %s === changed_files=%d changed_lines=%d" % (mode, total_files, total_lines))
    for fn, ln, old, new in samples:
        print("[%s:%d]" % (fn, ln))
        print("  - " + old)
        print("  + " + new)


if __name__ == "__main__":
    sys.exit(main())
