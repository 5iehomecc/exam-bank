# -*- coding: utf-8 -*-
"""幂等修复初中数学卷 Q 文件 + 源卷 MD 的排版问题（只改格式标记/空格，不增删题干文字）：
1) Tab 字符（源自生成脚本 \\t 被转义成 0x09，如 \\text/\\triangle）还原为字面 \\t；
2) 公式内单位移出到公式外：$2\\ \\text{cm}$ -> $2$ cm；$OA=2cm$ -> $OA=2$ cm；
3) 公式内部首尾空白 strip（保留 \\angle 1 这类命令与参数间合法空格）；
4) 汉字与 $ 边界补一个空格（中文标点例外，正则只匹配汉字）；
5) 公式外：汉字↔裸数字补空格；裸数字+单位补空格；单位后紧跟汉字补空格。
跳过：frontmatter、图片行(![)、含 [[ 的双链行（保护 #9-2 锚点）、源卷 H1 标题行（保护“第7章”）。

用法：
  python fix_spacing_units.py                       # dry-run，处理内置三卷（本批次）
  python fix_spacing_units.py --apply               # 写回内置三卷（首次备份到 tools/backup_spacing/<卷名>/）
  python fix_spacing_units.py --dir <卷夹> [--dir <卷夹2> ...] [--apply]
    --dir 可传绝对路径，或相对“初中数学”根目录的卷名；可重复传入。
默认 dry-run；加 --apply 写回（首次把原文件备份到 backup_spacing/<卷名>/）。
幂等：apply 后再次 dry-run 必须为 changed_files=0。
"""
import os, re, glob, shutil, argparse

BASE = r"D:\【Knowledge Notes】\12-试卷解析\试题题库\初中数学"
DEFAULT_VOLS = [
    "七下-数学-第7章相交线与平行线单元测试（基础卷）-20260504",
    "七下-数学-第7章相交线与平行线单元测试（提升卷）-20260504",
    "七下-数学-第9章平面直角坐标系单元测试（基础卷）-20260504",
]
HERE = os.path.dirname(os.path.abspath(__file__))
BAK = os.path.join(HERE, "backup_spacing")

# \text{} 显式包裹的单位（必为单位，可含单字母 m/s/g）
UNIT_TEXT = r"(?:cm/s|m/s|cm|mm|km|kg|mg|g|m|s)"
# 公式内裸单位：仅多字母单位，避免 $10-2t$、$2m$ 等代数变量被误拆
UNIT_IN = r"(?:cm/s|m/s|cm|mm|km|kg|mg)"
# 公式外裸单位：含单字母 m（米），但后置运算符/字母/数字时不匹配（排除 2m-1 这类代数式）
UNIT_OUT = r"(?:cm/s|m/s|cm|mm|km|kg|mg|m)"
RE_FORMULA = re.compile(r"\$([^$]*)\$")
RE_TAIL_TEXT = re.compile(r"^(.*?)(?:\\\s*)?\\text\{(" + UNIT_TEXT + r")\}\s*$")
RE_TAIL_NUMU = re.compile(r"^(.*?)(\d+(?:\.\d+)?)\s*(" + UNIT_IN + r")\s*$")
RE_HAN_D = re.compile(r"([\u4e00-\u9fff])\$")
RE_D_HAN = re.compile(r"\$([\u4e00-\u9fff])")
RE_HAN_N = re.compile(r"([\u4e00-\u9fff])(\d)")
RE_N_HAN = re.compile(r"(\d)([\u4e00-\u9fff])")
RE_NUMU_OUT = re.compile(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(" + UNIT_OUT + r")(?![A-Za-z0-9\-+*/^=<>])")
RE_HAN_SP_D = re.compile(r"([\u4e00-\u9fff]) {2,}\$")
RE_D_SP_HAN = re.compile(r"\$ {2,}([\u4e00-\u9fff])")


def fix_formula(m):
    inner = m.group(1)
    unit = None
    rest = inner
    mt = RE_TAIL_TEXT.match(inner)
    if mt:
        rest, unit = mt.group(1), mt.group(2)
    else:
        mn = RE_TAIL_NUMU.match(inner)
        if mn:
            rest, unit = mn.group(1) + mn.group(2), mn.group(3)
    rest = rest.strip().rstrip(" \\").strip()
    out = "$" + rest + "$"
    if unit:
        out += " " + unit
    return out


def fix_line(line, in_fm, is_h1):
    raw = line
    if "\t" in line:
        line = line.replace("\t", "\\t")
    if in_fm:
        return line, False
    if "![" in line or "[[" in line:
        return line, False
    # 1) 公式段：单位移出 + 内部首尾 strip
    line2 = RE_FORMULA.sub(fix_formula, line)
    # 2) 汉字与 $ 边界
    line2 = RE_HAN_SP_D.sub(r"\1 $", line2)
    line2 = RE_D_SP_HAN.sub(r"$ \1", line2)
    line2 = RE_HAN_D.sub(r"\1 $", line2)
    line2 = RE_D_HAN.sub(r"$ \1", line2)
    # 3) 保护公式段，处理公式外裸数字/单位
    store = []

    def stash(m):
        store.append(m.group(0))
        return "\x00%d\x00" % (len(store) - 1)

    line3 = RE_FORMULA.sub(stash, line2)
    if not is_h1:
        line3 = RE_HAN_N.sub(r"\1 \2", line3)
        line3 = RE_N_HAN.sub(r"\1 \2", line3)
        line3 = RE_NUMU_OUT.sub(r"\1 \2", line3)

    def unstash(m):
        return store[int(m.group(1))]

    line4 = re.sub(r"\x00(\d+)\x00", unstash, line3)
    return line4, (line4 != raw)


def resolve_targets(args):
    if args.dir:
        out = []
        for d in args.dir:
            if os.path.isabs(d):
                out.append(d)
            else:
                out.append(os.path.join(BASE, d))
        return out
    return [os.path.join(BASE, v) for v in DEFAULT_VOLS]


def main():
    ap = argparse.ArgumentParser(description="幂等修复数学卷 MD 空格/单位/Tab 排版")
    ap.add_argument("--apply", action="store_true", help="写回（默认仅 dry-run）")
    ap.add_argument("--dir", action="append", default=[],
                    help="卷目录（可重复）；绝对路径或相对初中数学根的卷名")
    args = ap.parse_args()
    apply = args.apply
    targets = resolve_targets(args)

    total_files = total_lines = 0
    samples = []
    for d in targets:
        v = os.path.basename(d.rstrip(os.sep))
        if not os.path.isdir(d):
            print("!! 跳过不存在目录：" + d)
            continue
        for fn in sorted(glob.glob(os.path.join(d, "*.md"))):
            with open(fn, encoding="utf-8") as f:
                lines = f.read().splitlines(keepends=True)
            in_fm = False
            fm_seen = False
            changed = 0
            out = []
            for i, line in enumerate(lines):
                s = line.strip()
                if i == 0 and s == "---":
                    in_fm, fm_seen = True, True
                elif in_fm and s == "---":
                    in_fm = False
                is_h1 = line.lstrip().startswith("# ")
                new, ch = fix_line(line, in_fm, is_h1)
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
    main()
