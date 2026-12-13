# -*- coding: utf-8 -*-
"""clean_ocr.py —— OCR 字符底稿（pNN.txt / 任意 txt）→ 待豆包定稿草稿（*.clean.txt）

定位（与 tools/fix_spacing_units.py 区分，勿混用）：
- fix_spacing_units.py 作用于“已成型 MD”，处理 $ 边界 / 单位外移 / 汉字数字空格；
- 本脚本作用于“OCR 原始纯文本底稿”，在 MD 格式化之前，只做高置信、可追溯的文本层清洗：
  页脚页码、高置信水印/手机号/长编号、平行符号受控映射、填空线规范化与填空后空格、
  空白与中文间空格；并把“脚本不能自动决定”的内容（图内标签碎行、疑似上标/下标/拆散分数/
  字符误识）写进报告，交豆包对照原图定稿。

硬边界：
1. 不重建公式语义：不把 (α−35)2 自动改成平方、不重组拆散分数、不补丢失的 ∠ 或点名字母；
2. 不删除低置信内容：疑似水印乱码、图内标签碎行只在报告里列出，不静默删除；
3. 原始输入只读不改，结果写到独立 clean/ 目录，重复运行天然幂等；
4. 所有自动删除 / 替换都进 clean_report.md，可回滚、可复核。

用法（仓库根 D:\\【Knowledge Notes】\\12-试卷解析 下）：
  python 试题题库\\解析规则\\tools\\ocr\\clean_ocr.py --input <file.txt 或 目录>
      [--out-dir DIR] [--pattern "PP-OCRv6_p*.txt"] [--total-pages 32]

目录输入默认处理 *.txt，自动排除 *.clean.txt 与 doubao_* 对照稿；
单文件输入默认输出到 <文件所在目录>\\clean\\<stem>.clean.txt。
"""
import os
import re
import sys
import argparse
from datetime import datetime

# ---------------------------------------------------------------- 规则常量

# URL（水印常见），先于平行符号处理，避免 http:// 的 // 被误映射
RE_URL = re.compile(r"https?://\S+|www\.\S+", re.I)

# 11 位手机号（前后非数字，避免吃掉长编号的一部分）
RE_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
# 整行 8~12 位纯数字：水印订单号 / 手机号残片（短数字如答案分子 18/54/90 不匹配）
RE_LONGNUM_LINE = re.compile(r"^\d{8,12}$")
# 高置信水印关键词（“更多负”是“更多资料”被 OCR 成的残片）
RE_WM_KW = re.compile(
    r"微信|公众号|扫码关注|更多资料|更多负|更多资|添加.{0,8}(?:微信|QQ|老师)"
    r"|QQ\s*[:：]?\s*\d{5,}|资料分享|领取资料|关注.{0,4}公众号"
)

# 页脚：n/N（分母显式指定或 >=20 才判页脚，保护 1/2、54/11 这类分数答案）
RE_FOOTER_FRAC = re.compile(r"^(\d{1,3})\s*/\s*(\d{1,3})$")
# 中文页脚：兼容「第2页/共13页」「第2页 共13页」「第2页/13页」「第2页」。
# 注意 /共 是“斜杠+共”两个字符，不能放进同一个字符类 [/共]（那只匹配其一）。
RE_FOOTER_CN = re.compile(
    r"^第\s*\d{1,3}\s*页"
    r"(?:\s*[/／]?\s*共?\s*\d{1,3}\s*页?)?\s*$"
)

# 平行符号受控映射（仅“字母变量两侧”的非标准变体）。
# 注意：故意不含已规范的 ∥，否则链式 a//b//c 会被“N ∥ a”先吃掉中间字母导致尾部漏替换；
# 靠 R4 迭代到稳定处理链式。数字分数 280/3 左侧是数字不匹配；行首罗马数字 I/Ⅱ 左侧非字母不匹配。
# |/ 是 ∥ 被识成“竖线+斜杠”（如 MN|/GH），与双竖线 || 区分，故单列 \|/。
# 单斜杠 / 风险高：小写 m/min、x/y 多为单位/分式，不能自动改平行（通州初二卷曾把 m/min
# 残片 m/m 误映射成 m ∥ m）。故单 / 仅在“左侧为大写几何点/线段名”时映射（EF/MN、CP/a，
# 右侧可为大写点名或小写直线名 a）；左侧小写（m/min、x/y）不映射。
# 双斜杠 // 与 II/ll/||/|/‖/1/ 是 ∥ 的强误识，两侧大小写均可（含平行直线 a//b）。
RE_PARALLEL_STRONG = re.compile(
    r"([A-Za-z])\s*(?://|II|ll|\|\||\|/|‖|[Il1]\s*/)\s*([A-Za-z])"
)
RE_PARALLEL_CAPSLASH = re.compile(r"([A-Z])\s*/\s*([A-Za-z])")

# 角符号后多余空格
RE_ANGLE_SP = re.compile(r"∠\s+")

# 填空线：连续下划线 / 全角下划线 / 波浪线 → 统一 ___（单个 _ 可能是下标，不动）
RE_BLANK_UNDER = re.compile(r"[_＿﹍﹎]{2,}")
# 空括号填空：（    ）/ (    ) → （___）
RE_BLANK_PAREN = re.compile(r"[（(]\s{2,}[)）]")
# 填空后紧跟标点补一个空格（不含括号，括号是包裹符；幂等）
RE_BLANK_PUNCT = re.compile(r"___\s*([。．，,；;：:、%])")

# 中文之间的空白（含全角空格）删除；中文与数字/字母/符号之间保留单空格
RE_HAN_SP = re.compile(r"([\u4e00-\u9fff])[ \t\u3000]+(?=[\u4e00-\u9fff])")
RE_MULTI_SP = re.compile(r"[ \t\u3000]{2,}")

# ---- 候选检测（只报告，不改文本）----
# 疑似图内标签碎行：1~4 个字符，由字母/数字/数学符号组成，且不是题号
RE_FIG_LABEL = re.compile(r"^[A-Za-z0-9∠°αβγδ△⊥∥/\-—.、（）()]{1,4}$")
RE_QNO = re.compile(r"^\d{1,3}\s*[.、．]")
# 疑似上标丢失：)2+  )2，  )2.  等（平方被识成普通数字）
RE_SUP = re.compile(r"[)）]\s*\d{1,2}(?=[+\-*/=，,。；;、\s]|$)")
# 疑似下标丢失：大写点名字母紧跟数字（M1/N1/P00），排除 ∠1、图1、第1
RE_SUB = re.compile(r"(?<![A-Za-z∠图第点式])([A-Z])\d{1,2}(?![0-9°])")
# 疑似拆散分数 / 孤立数值行（答案区常见分子分母被拆成独立行）
RE_ISO_NUM = re.compile(r"^\d{1,3}°?$")
# 疑似字符误识：15f（t→f）、P00（Q→0）
RE_OCR_SUSPECT = re.compile(r"\d[fF](?![A-Za-z])|[A-Z]{1,2}0{2,}(?![0-9])")
# 疑似机构/水印残片（只报告、不自动删）：北京优学、优学、网校、培优等；
# 候选检测另限短行（<=10 字符），避免误伤含“北京/教育”的正常题干长句。
RE_WM_ORG_CAND = re.compile(
    r"北京\s*(?:优学|学|教育|学堂)?|优学|网校|学堂|培优|名师|学霸|教辅|教育科技"
)


def clean_text(raw, total_pages, report):
    """返回清洗后的行列表 [(orig_lineno, cleaned_line), ...]；report 收集统计与候选。"""
    out = []
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    def add_stat(key, detail):
        report["stats"].setdefault(key, []).append(detail)

    for idx, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            continue

        # R1 URL（水印）直接移除并记录
        if RE_URL.search(line):
            urls = RE_URL.findall(line)
            line = RE_URL.sub("", line)
            add_stat("url", (idx, raw_line.strip(), "移除 URL: " + " ".join(urls)))

        # R3 页脚页码（独立行）
        m = RE_FOOTER_FRAC.match(line)
        is_footer = False
        if m:
            n, d = int(m.group(1)), int(m.group(2))
            if (total_pages and d == total_pages and 1 <= n <= d) or \
               (not total_pages and d >= 20 and 1 <= n <= d):
                is_footer = True
                add_stat("footer", (idx, line, "页脚 n/%s" % d))
        if not is_footer and RE_FOOTER_CN.match(line):
            is_footer = True
            add_stat("footer", (idx, line, "页脚“第 X 页”"))
        if is_footer:
            continue

        # R2 高置信水印：手机号 / 整行长数字 / 关键词
        removed_parts = []
        if RE_PHONE.search(line):
            removed_parts += RE_PHONE.findall(line)
            line = RE_PHONE.sub("", line)
        if RE_LONGNUM_LINE.match(line):
            removed_parts.append(line)
            line = ""
        if RE_WM_KW.search(line):
            hit = RE_WM_KW.search(line).group(0)
            removed_parts.append("关键词:" + hit)
            line = RE_WM_KW.sub("", line)
        if removed_parts:
            add_stat("watermark", (idx, raw_line.strip(), "；".join(removed_parts)))
        if not line.strip():
            continue

        # R4 平行符号受控映射（记录每处原文→新文；迭代到稳定以处理 a//b//c 链式）
        def _repl_parallel(mt):
            a, b = mt.group(1), mt.group(2)
            add_stat("parallel", (idx, mt.group(0), "%s ∥ %s" % (a, b)))
            return "%s ∥ %s" % (a, b)
        _prev = None
        while _prev != line:
            _prev = line
            line = RE_PARALLEL_STRONG.sub(_repl_parallel, line)
            line = RE_PARALLEL_CAPSLASH.sub(_repl_parallel, line)

        # R5 角符号空格
        if RE_ANGLE_SP.search(line):
            line = RE_ANGLE_SP.sub("∠", line)

        # R6 填空线
        if RE_BLANK_UNDER.search(line):
            n = len(RE_BLANK_UNDER.findall(line))
            add_stat("blank_under", (idx, line.strip(), "连续下划线→___ ×%d" % n))
            line = RE_BLANK_UNDER.sub("___", line)
        if RE_BLANK_PAREN.search(line):
            add_stat("blank_paren", (idx, line.strip(), "空括号→（___）"))
            line = RE_BLANK_PAREN.sub("（___）", line)
        if RE_BLANK_PUNCT.search(line):
            add_stat("blank_punct", (idx, line.strip(), "填空后补空格"))
            line = RE_BLANK_PUNCT.sub(r"___ \1", line)

        # R7 空白规范化
        prev = None
        while prev != line:
            prev = line
            line = RE_HAN_SP.sub(r"\1", line)
        line = RE_MULTI_SP.sub(" ", line).strip()
        if not line:
            continue

        out.append((idx, line))

    # ---- 候选检测（基于清洗后行，只报告）----
    for lineno, line in out:
        if RE_FIG_LABEL.match(line) and re.search(r"[A-Za-z]", line) and not RE_QNO.match(line):
            report["candidates"]["fig_label"].append((lineno, line))
        if RE_SUP.search(line):
            report["candidates"]["superscript"].append((lineno, line))
        if RE_SUB.search(line):
            report["candidates"]["subscript"].append((lineno, line))
        if RE_ISO_NUM.match(line):
            report["candidates"]["iso_num"].append((lineno, line))
        if RE_OCR_SUSPECT.search(line):
            report["candidates"]["suspect"].append((lineno, line))
        if len(line) <= 10 and RE_WM_ORG_CAND.search(line):
            report["candidates"]["wm_candidate"].append((lineno, line))

    return out


def render_report(fname, raw_path, out_path, report, total_pages):
    s = []
    s.append("# clean_ocr 清洗报告 — %s" % fname)
    s.append("")
    s.append("- 生成时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    s.append("- 输入：`%s`" % raw_path)
    s.append("- 输出：`%s`" % out_path)
    s.append("- 总页数参数：%s" % (total_pages if total_pages else "未指定（页脚按分母≥20 保守判定）"))
    s.append("")
    s.append("## 一、自动处理统计（均可回滚，原始底稿未改动）")
    s.append("")
    stat_titles = [
        ("footer", "删除页脚页码"),
        ("watermark", "删除水印/手机号/长编号"),
        ("url", "移除 URL"),
        ("parallel", "平行符号受控映射"),
        ("blank_under", "填空下划线规范化"),
        ("blank_paren", "空括号填空规范化"),
        ("blank_punct", "填空后标点补空格"),
    ]
    any_stat = False
    for key, title in stat_titles:
        items = report["stats"].get(key, [])
        if not items:
            continue
        any_stat = True
        s.append("### %s（%d）" % (title, len(items)))
        for ln, old, note in items:
            s.append("- L%d `%s` —— %s" % (ln, old.replace("`", "'"), note))
        s.append("")
    if not any_stat:
        s.append("（本文件无自动处理项）")
        s.append("")

    s.append("## 二、需豆包对照原图定稿（脚本不自动改）")
    s.append("")
    cand_titles = [
        ("fig_label", "疑似图内标签碎行（可能是几何图点名字母，需对照原图决定保留/转图注）"),
        ("superscript", "疑似上标丢失（如 (α−35)2 应为平方，需回原图确认）"),
        ("subscript", "疑似下标丢失（如 M1/N1 应为 M₁/N₁，需回原图确认）"),
        ("iso_num", "疑似孤立数值行（答案区可能是被拆散的分数分子/分母）"),
        ("suspect", "疑似字符误识（如 15f→15t°、P00→PQ）"),
        ("wm_candidate", "疑似机构/水印残片（如“北京优学”，脚本不自动删，需对照原图确认）"),
    ]
    any_cand = False
    for key, title in cand_titles:
        items = report["candidates"].get(key, [])
        if not items:
            continue
        any_cand = True
        s.append("### %s（%d）" % (title, len(items)))
        for ln, line in items[:80]:
            s.append("- L%d `%s`" % (ln, line.replace("`", "'")))
        if len(items) > 80:
            s.append("- ……其余 %d 条见 clean 草稿/原始底稿" % (len(items) - 80))
        s.append("")
    if not any_cand:
        s.append("（无候选）")
        s.append("")
    return "\n".join(s)


def process_file(path, out_dir, total_pages):
    with open(path, "r", encoding="utf-8-sig") as f:
        raw = f.read()
    report = {"stats": {}, "candidates": {k: [] for k in
              ["fig_label", "superscript", "subscript", "iso_num", "suspect", "wm_candidate"]}}
    rows = clean_text(raw, total_pages, report)
    stem = os.path.splitext(os.path.basename(path))[0]
    out_path = os.path.join(out_dir, stem + ".clean.txt")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(line for _, line in rows) + "\n")
    report_md = render_report(os.path.basename(path), path, out_path, report, total_pages)
    return out_path, report_md, report, len(rows)


def main():
    ap = argparse.ArgumentParser(description="OCR 底稿 → 待定稿草稿（高置信清洗 + 候选报告）")
    ap.add_argument("--input", required=True, help="单个 .txt 文件或目录")
    ap.add_argument("--out-dir", default=None, help="输出目录（默认 <输入目录>/clean）")
    ap.add_argument("--pattern", default="*.txt", help="目录输入时的 glob，默认 *.txt")
    ap.add_argument("--total-pages", type=int, default=None, help="试卷总页数，用于精确识别 n/N 页脚")
    args = ap.parse_args()

    in_abs = os.path.abspath(args.input)
    if not os.path.exists(in_abs):
        print("!! 输入不存在：" + in_abs)
        sys.exit(1)

    if os.path.isfile(in_abs):
        files = [in_abs]
        default_out = os.path.join(os.path.dirname(in_abs), "clean")
    else:
        import glob
        files = sorted(glob.glob(os.path.join(in_abs, args.pattern)))
        files = [p for p in files
                 if not os.path.basename(p).startswith("doubao_")
                 and not os.path.basename(p).endswith(".clean.txt")]
        default_out = os.path.join(in_abs, "clean")

    if not files:
        print("!! 没有匹配的 .txt 文件（pattern=%s）" % args.pattern)
        sys.exit(1)

    out_dir = os.path.abspath(args.out_dir) if args.out_dir else default_out
    os.makedirs(out_dir, exist_ok=True)

    summary = []
    all_reports = []
    for p in files:
        out_path, report_md, report, nrows = process_file(p, out_dir, args.total_pages)
        n_stat = sum(len(v) for v in report["stats"].values())
        n_cand = sum(len(v) for v in report["candidates"].values())
        summary.append((os.path.basename(p), nrows, n_stat, n_cand))
        all_reports.append(report_md)
        print("[OK] %s -> %s（保留 %d 行，自动处理 %d 处，候选 %d 条）"
              % (os.path.basename(p), os.path.basename(out_path), nrows, n_stat, n_cand))

    # 目录批量时额外写汇总报告；单文件也写一份同名报告
    report_path = os.path.join(out_dir, "clean_report.md")
    header = ["# clean_ocr 批量清洗汇总", "",
              "- 生成时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "- 输入：`%s`" % in_abs,
              "- 总页数参数：%s" % (args.total_pages if args.total_pages else "未指定"),
              "",
              "| 文件 | 保留行数 | 自动处理处数 | 候选条数 |",
              "|---|---:|---:|---:|"]
    for name, nrows, nstat, ncand in summary:
        header.append("| %s | %d | %d | %d |" % (name, nrows, nstat, ncand))
    header.append("")
    with open(report_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(header) + "\n\n---\n\n" + "\n\n---\n\n".join(all_reports))
    print("[REPORT] " + report_path)


if __name__ == "__main__":
    main()
