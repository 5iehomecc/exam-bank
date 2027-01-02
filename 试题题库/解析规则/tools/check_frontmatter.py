#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""frontmatter 元数据只读体检（阶段 B 拆题产物）。

校验每个 Q 文件头部 YAML frontmatter 的 id / source / knowledge / tags：
  FAIL（阻断，退出码 1）：
    - no-frontmatter  剥 BOM 后仍缺 `---` 分隔块
    - no-id           缺 id 字段
    - id-mismatch     id 与文件名（去扩展名）不一致
  WARN（不阻断，历史遗留人工复核）：
    - dup-id          id 跨文件重复（跨卷撞号）
    - dangling-knowledge  knowledge 值未在对应学科体系文件标题中收录
    - no-tags         tags 为空
    - no-source       source 为空
    - source-not-link source 既非双链 `[[...]]`（URL / 裸标量，历史遗留）
    - bom             文件带 UTF-8 BOM

只做元数据结构体检，不校验题干 / 解析内容。历史已同步卷不回改，WARN 仅列候选。

用法:
    python check_frontmatter.py --dir <试卷文件夹>
    python check_frontmatter.py --root <学科目录> [--json out.json]
"""
import argparse
import json
import re
from pathlib import Path

EXTS = ".md"
SKIP_PARTS = {"backup", "cache", "backup_png", "backup_autocrop", "【待处理】"}
ID_RE = re.compile(r"-Q\d+\.md$")

FM_RE = re.compile(r"^---\n(.*?)\n---", re.S)
# 单行列表：key: ["a","b"] / key: [a, b] / key: "a"
INLINE_RE = re.compile(r"^([A-Za-z_]+):\s*(.*)$")


def skipped(p: Path, root: Path) -> bool:
    # 只判定相对 root 之下的路径段，避免 root 自身或祖先目录名命中而误跳
    try:
        rel = p.relative_to(root)
    except ValueError:
        return True
    return any(part in SKIP_PARTS or part.startswith("backup") for part in rel.parts)


def split_inline(val: str):
    val = val.strip()
    if val.startswith("[") and val.endswith("]"):
        val = val[1:-1]
    val = val.strip()
    if not val:
        return []
    out = []
    for x in val.split(","):
        x = x.strip().strip('"').strip("'").strip()
        if x:
            out.append(x)
    return out


def parse_frontmatter(text: str) -> dict:
    """轻量 YAML 解析，值统一为 list；支持单行内联与多行 `-` 列表。"""
    m = FM_RE.search(text)
    if not m:
        return {}
    body = m.group(1)
    data: dict[str, list] = {}
    lines = body.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        mi = INLINE_RE.match(ln)
        if mi:
            key, val = mi.group(1), mi.group(2)
            if val.strip() == "":
                # 多行列表：后续缩进行 `- item`
                items = []
                j = i + 1
                while j < len(lines) and (lines[j].startswith("  - ") or lines[j].startswith("\t- ")):
                    items.append(lines[j].strip()[2:].strip().strip('"').strip("'"))
                    j += 1
                data[key] = items
                i = j
                continue
            data[key] = split_inline(val)
        i += 1
    return data


def subject_of(p: Path) -> str:
    s = str(p)
    if "物理" in s:
        return "物理"
    if "化学" in s:
        return "化学"
    if "英语" in s:
        return "英语"
    if "语文" in s:
        return "语文"
    return "数学"


def load_kp_titles(rules_dir: Path) -> dict:
    """学科 -> 体系文件标题文本集合。"""
    titles: dict[str, set] = {}
    for f in rules_dir.glob("【初中*知识点体系-*.md"):
        subj = None
        for s in ("数学", "物理", "化学", "英语", "语文"):
            if s in f.name:
                subj = s
                break
        if not subj:
            continue
        t = set()
        for ln in f.read_text(encoding="utf-8").splitlines():
            hm = re.match(r"^#{2,4}\s+(.*?)\s*$", ln)
            if hm:
                t.add(hm.group(1).strip())
        titles[subj] = t
    return titles


def check_file(p: Path, kp_titles: dict):
    tags: list[str] = []
    fail: list[str] = []
    raw = p.read_bytes()
    has_bom = raw[:3] == b"\xef\xbb\xbf"
    text = raw.decode("utf-8-sig", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    fm = parse_frontmatter(text)
    if not fm:
        fail.append("no-frontmatter")
        return fail, tags, {"bom": has_bom}

    fid = (fm.get("id") or [""])[0]
    if not fid:
        fail.append("no-id")
    elif fid != p.stem:
        fail.append("id-mismatch")

    knowledge = fm.get("knowledge") or []
    tags_yaml = fm.get("tags") or []
    source = (fm.get("source") or [""])[0]

    subj = subject_of(p)
    sys_titles = kp_titles.get(subj)
    if sys_titles is not None:
        for k in knowledge:
            if k and k not in sys_titles:
                tags.append("dangling-knowledge")

    if not tags_yaml:
        tags.append("no-tags")
    if not source:
        tags.append("no-source")
    elif not source.strip().startswith("[["):
        tags.append("source-not-link")
    if has_bom:
        tags.append("bom")

    info = {"bom": has_bom, "id": fid, "knowledge": knowledge, "source": source}
    return fail, tags, info


def main():
    ap = argparse.ArgumentParser(description="frontmatter 元数据只读体检")
    ap.add_argument("--dir")
    ap.add_argument("--root")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    root = Path(a.dir) if a.dir else Path(a.root) if a.root else None
    if root is None or not root.is_dir():
        print("!! 需 --dir <试卷文件夹> 或 --root <目录>")
        return 2

    rules_dir = Path(__file__).resolve().parent.parent
    kp_titles = load_kp_titles(rules_dir)

    skip = bool(a.root)
    files = [p for p in root.rglob("*" + EXTS) if ID_RE.search(p.name) and (not skip or not skipped(p, root))]
    files.sort()

    # 第一遍：收集 id 以判重
    id_map: dict[str, list[str]] = {}
    infos: dict[str, dict] = {}
    fails: dict[str, list[str]] = {}
    warns: dict[str, list[str]] = {}

    for p in files:
        fail, wtags, info = check_file(p, kp_titles)
        key = str(p)
        fails[key] = fail
        warns[key] = wtags
        infos[key] = info
        fid = info.get("id") or p.stem
        id_map.setdefault(fid, []).append(str(p))

    dup_ids = {k for k, v in id_map.items() if len(v) > 1}

    rows = []
    n_fail = n_warn = 0
    for p in files:
        key = str(p)
        name = p.name
        fail = fails[key]
        wtags = list(warns[key])
        if infos[key].get("id") in dup_ids:
            wtags.append("dup-id")
        level = "FAIL" if fail else ("WARN" if wtags else "OK")
        if level == "FAIL":
            n_fail += 1
        elif level == "WARN":
            n_warn += 1
        tags = ",".join(fail + wtags)
        rel = p.relative_to(root)
        rows.append({"file": name, "rel": str(rel), "level": level, "tags": tags,
                     "id": infos[key].get("id", ""),
                     "knowledge": infos[key].get("knowledge", [])})
        if level != "OK":
            print("[%s] %s  %s" % (level, name, tags))
            if fail:
                print("      详情: " + "; ".join(fail))

    print("\n检查 %d 个 Q 文件：FAIL %d / WARN %d / OK %d" %
          (len(files), n_fail, n_warn, len(files) - n_fail - n_warn))

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"root": str(root), "fails": n_fail, "warns": n_warn,
                       "dup_ids": sorted(dup_ids), "rows": rows},
                      f, ensure_ascii=False, indent=2)
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
