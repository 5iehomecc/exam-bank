# -*- coding: utf-8 -*-
"""幂等修复初中数学卷 Q 文件 + 源卷 MD 的排版问题（只改格式标记/空格，不增删题干文字）：
1) Tab 字符（源自生成脚本 \\t 被转义成 0x09，如 \\text/\\triangle）还原为字面 \\t；
2) 公式内符号单位归一（Rules 1.7，整体保留在 $...$ 内，去除 text 包裹与数值间空格，不再移出）：$2\\ \\text{cm}$ -> $2cm$、$OA=2 cm$ -> $OA=2cm$；
3) 公式内部首尾空白 strip（保留 \\angle 1 这类命令与参数间合法空格）；
4) 汉字与 $ 边界补一个空格（中文标点例外，正则只匹配汉字）；
5) 公式外：汉字↔裸数字补空格；数字+符号单位的连续量交由 wrap_bare_letters.py 整体包裹为 $40m$，本脚本不再外移或加空格。
跳过：frontmatter、图片行(![)、含 [[ 的双链行（保护 #9-2 锚点）、源卷 H1 标题行（保护“第7章”）。

用法：
  python fix_spacing_units.py --dir <试卷文件夹> [--dir <试卷文件夹2> ...] [--apply]
    --dir 可传绝对路径，或相对“初中数学”根目录的卷名；可重复传入。
  不带 --dir 时打印用法并退出（不再内置默认卷，避免误扫旧批次）。
默认 dry-run；加 --apply 写回（首次把原文件备份到 backup_spacing/<卷名>/）。
幂等：apply 后再次 dry-run 必须为 changed_files=0。
"""
import os, re, glob, shutil, argparse, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 本脚本位于 试题题库\解析规则\tools\，上两级到 试题题库，再进 初中数学
BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "初中数学")
# 不再内置默认卷；无 --dir 时安全退出，避免误扫历史批次
DEFAULT_VOLS = []
BAK = os.path.join(HERE, "backup_spacing")

# 符号单位白名单（Rules 1.7）：仅这些拉丁单位在 \text{} 或数值后按单位归一；
# 中文文本（\text{绿球}）、\text{Rt} 等不在白名单，保持原样。
UNIT_TEXT = r"(?:cm/s|m/s|km/h|cm|mm|km|kg|mg|min|h|ml|g|m|s)"
RE_FORMULA = re.compile(r"\$([^$]*)\$")
# 公式内 \text{单位} 去包裹：$2\ \text{cm}$ -> $2cm$
RE_TEXT_UNIT = re.compile(r"\\text\{\s*(" + UNIT_TEXT + r")\s*\}")
# 公式内数值与单位间的空格/反斜杠空格删除：$2 cm$ / $2\ cm$ -> $2cm$；
# 单位后接运算符/字母/数字时视为代数式变量（如 $2m-1$），不处理
RE_NUM_SPACE_UNIT = re.compile(
    r"(\d+(?:\.\d+)?)\s*\\?\s+(" + UNIT_TEXT + r")(?![A-Za-z0-9\-+*/^=<>])"
)
RE_HAN_D = re.compile(r"([\u4e00-\u9fff])\$")
RE_D_HAN = re.compile(r"\$([\u4e00-\u9fff])")
RE_HAN_N = re.compile(r"([\u4e00-\u9fff])(\d)")
RE_N_HAN = re.compile(r"(\d)([\u4e00-\u9fff])")
RE_HAN_SP_D = re.compile(r"([\u4e00-\u9fff]) {2,}\$")
RE_D_SP_HAN = re.compile(r"\$ {2,}([\u4e00-\u9fff])")


def fix_formula(m):
    inner = m.group(1)
    # 1) \text{符号单位} 去 \text{} 包裹，单位并入公式（$2\ \text{cm}$ -> $2cm$）
    inner = RE_TEXT_UNIT.sub(r"\1", inner)
    # 2) 数值与单位间空格删除（$2 cm$ / $2\ cm$ -> $2cm$）；代数式变量不处理
    inner = RE_NUM_SPACE_UNIT.sub(r"\1\2", inner)
    # 3) 内部首尾空白 strip（保留 \angle 1 这类命令与参数间合法空格）
    inner = inner.strip().rstrip(" \\").strip()
    return "$" + inner + "$"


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
        # 公式外数字+符号单位不再外移加空格；连续量由 wrap_bare_letters.py 整体包裹为 $40m$

    def unstash(m):
        return store[int(m.group(1))]

    line4 = re.sub(r"\x00(\d+)\x00", unstash, line3)
    return line4, (line4 != raw)


def resolve_targets(args):
    if not args.dir:
        return []
    out = []
    for d in args.dir:
        if os.path.isabs(d):
            out.append(d)
        else:
            out.append(os.path.join(BASE, d))
    return out


def main():
    ap = argparse.ArgumentParser(description="幂等修复数学卷 MD 空格/单位/Tab 排版")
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
    sys.exit(main())
