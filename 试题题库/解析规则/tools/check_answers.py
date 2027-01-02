# -*- coding: utf-8 -*-
"""答案字段体检（只读，不验算数学正确性）。

检查 Q 文件【答案】是否存在、格式是否合法；不判断答案对错，只报结构缺失 /
格式异常 / 疑似错位。与 check_callout（四段结构）互补。

取值口径：【答案】标签同行为空时，回溯后续连续引用行，直到下一个
【考点】/【解析】/【易错点】标签，拼接作为答案值（兼容答案换行的卷）。

标签：
  - empty        回溯后仍无实质答案（FAIL）
  - bad-choice   题干含 (A) 选项，但答案不是 A–D（多选连写如 AC 另标）
  - too-long     答案过长且无小问分隔符，疑似把题干 / 解析误填进答案
  - placeholder  答案为纯“略 / 见解析 / 待确认 / ? / TODO”等占位（证明题“见解析”属正常，单列供人工判断）

分级：empty 为 FAIL；其余为 WARN。退出码：存在 empty 为 1，仅 WARN 为 0；目录缺失 2。

用法:
  python check_answers.py --dir <试卷文件夹>
  python check_answers.py --root <学科目录> [--json out.json]
"""
import argparse
import json
import re
from pathlib import Path

EXTS = ".md"
SKIP_PARTS = {"backup", "cache", "backup_png", "【待处理】"}
TAGS = ("【考点】", "【解析】", "【易错点】")
CHOICE_RE = re.compile(r"\(A\)")
ANS_RE = re.compile(r"【答案】(.*)")
PLACEHOLDER = re.compile(r"^\s*(略|待确认|待补|待解|\?|？|TODO|xxx|XXX)\s*$")
# 多问标记：带括号小问 / 圈号 / 分号，出现即视为综合题长答案，豁免过长判定
SUBQ_RE = re.compile(r"[(（]\d+[)）]|①|②|③|④|⑤|；|;")
# 证明 / 多解 / 开放列举标记，出现即视为正常长答案，豁免过长判定
LONG_OK_RE = re.compile(r"证明|∵|begin\{cases\}|或|不唯一|等，|等\.|详见")
MAX_LEN = 120


def skipped(p: Path, root: Path) -> bool:
    # 只判定相对 root 之下的路径段，避免 root 自身或祖先目录名命中而误跳
    try:
        rel = p.relative_to(root)
    except ValueError:
        return True
    return any(part in SKIP_PARTS or part.startswith("backup") for part in rel.parts)


def extract_answer(lines):
    """返回 (答案值, 答案起始行号)；取不到返回 ('', -1)。"""
    start = None
    for i, ln in enumerate(lines):
        m = ANS_RE.search(ln)
        if m:
            start = i
            val = m.group(1).strip()
            break
    if start is None:
        return "", -1
    if val:
        return val, start
    # 同行空：回溯后续引用行直到下一个标签
    buf = []
    for ln in lines[start + 1:]:
        s = ln.strip()
        if any(t in ln for t in TAGS):
            break
        if s.startswith(">"):
            buf.append(s.lstrip(">").strip())
        elif s == "":
            continue
        else:
            break
    return " ".join(x for x in buf if x), start


def check(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    body = "\n".join(lines)
    ans, _ = extract_answer(lines)
    tags = []
    if not ans:
        tags.append("empty")
        return tags, ans

    is_choice = bool(CHOICE_RE.search(body))
    compact = ans.replace(" ", "").replace("$", "")
    compact = compact.strip("()（）")
    # 综合题（答案含小问标记）不做选择题合法性判定
    if is_choice and not SUBQ_RE.search(ans):
        if re.fullmatch(r"[A-D]", compact):
            pass
        else:
            tags.append("bad-choice")

    if len(ans) > MAX_LEN and not SUBQ_RE.search(ans) and not LONG_OK_RE.search(ans):
        tags.append("too-long")

    if PLACEHOLDER.match(ans):
        tags.append("placeholder")

    return tags, ans


def collect(root, skip=True):
    for p in root.rglob("*-Q*.md"):
        if p.suffix == EXTS and re.search(r"-Q\d+\.md$", p.name) and (not skip or not skipped(p, root)):
            yield p


def main():
    ap = argparse.ArgumentParser(description="答案字段体检（只读，不验算对错）")
    ap.add_argument("--dir")
    ap.add_argument("--root")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    root = Path(a.dir) if a.dir else Path(a.root) if a.root else None
    if root is None or not root.is_dir():
        print("!! 需 --dir <试卷文件夹> 或 --root <目录>")
        return 2

    rows, fails, warns = [], 0, 0
    for p in collect(root, skip=bool(a.root)):
        try:
            tags, ans = check(p)
        except Exception as e:
            tags, ans = ["read-error"], str(e)
        level = "FAIL" if "empty" in tags or "read-error" in tags else ("WARN" if tags else "OK")
        if level == "FAIL":
            fails += 1
        elif level == "WARN":
            warns += 1
        rows.append({"file": p.name, "level": level, "tags": ",".join(tags),
                     "answer": ans[:80]})
        if level != "OK":
            print("[%s] %s  %s" % (level, p.name, ",".join(tags)))
            if ans:
                print("      答案: " + ans[:70])

    print("\n检查 %d 个 Q 文件：FAIL %d / WARN %d / OK %d" %
          (len(rows), fails, warns, len(rows) - fails - warns))

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"root": str(root), "fails": fails, "warns": warns, "rows": rows},
                      f, ensure_ascii=False, indent=2)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
