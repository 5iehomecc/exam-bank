#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""索引 ↔ 磁盘只读对账（questions.json 与题库文件一致性）。

对照仓库根 `questions.json` 与磁盘 `试题题库/` 下的 Q 文件：
  FAIL（不一致，需 rebuild 索引或排查）：
    - orphan-item    索引条目 rel 指向的磁盘文件不存在（已删 / 移动 / 改名）
    - missing-index  磁盘 Q 文件未被索引（id 未出现在 items）
    - id-mismatch    item.id 与 rel 文件名（去扩展名）不一致
  WARN（信息 / 历史遗留候选）：
    - dup-id         索引内 id 重复（跨卷撞号，历史卷不回改）
    - meta-count     meta.count 与 items 实际条数不符

不修改索引、不重建、不写盘。漏索引常见原因：文件名不匹配 `-Q\\d+.md`、缺 frontmatter。

用法:
    python check_index.py [--index questions.json] [--repo <仓库根>] [--json out.json]
"""
import argparse
import json
import re
from pathlib import Path

ID_FILE_RE = re.compile(r"-Q\d+\.md$")
SKIP_PARTS = {"backup", "cache", "backup_png", "backup_autocrop", "【待处理】"}


def skipped(p: Path) -> bool:
    return any(part in SKIP_PARTS for part in p.parts)


def rel_to_disk(rel: str, repo: Path) -> Path:
    """item.rel 形如 `12-试卷解析/试题题库/初中数学/.../x.md`，按 `试题题库/` 定位到仓库。"""
    marker = "试题题库/"
    if marker in rel:
        return repo / marker.strip("/") / rel.split(marker, 1)[1]
    return repo / rel


def main():
    ap = argparse.ArgumentParser(description="索引 ↔ 磁盘只读对账")
    ap.add_argument("--index", default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    repo = Path(a.repo).resolve() if a.repo else Path(__file__).resolve().parents[3]
    index_path = Path(a.index).resolve() if a.index else repo / "questions.json"
    if not index_path.is_file():
        print("!! 找不到索引：%s" % index_path)
        return 2

    data = json.loads(index_path.read_text(encoding="utf-8"))
    items = data.get("items", [])
    meta = data.get("meta", {})

    # 磁盘 Q 文件
    bank = repo / "试题题库"
    disk_files = sorted(p for p in bank.rglob("*.md") if ID_FILE_RE.search(p.name) and not skipped(p))
    disk_ids = {p.stem for p in disk_files}

    idx_ids = [it.get("id", "") for it in items]
    idx_id_set = set(idx_ids)

    rows = []
    fails, warns = [], []

    # 1. 索引条目 ↔ 磁盘文件
    for it in items:
        rel = it.get("rel", "")
        fid = it.get("id", "")
        disk = rel_to_disk(rel, repo)
        probs = []
        if not disk.is_file():
            probs.append("orphan-item")
        if fid and disk.name and fid != disk.stem:
            probs.append("id-mismatch")
        if probs:
            fails.append({"file": Path(rel).name, "id": fid, "rel": rel, "tags": ",".join(probs)})
            rows.append({"file": Path(rel).name, "level": "FAIL", "tags": ",".join(probs), "id": fid})

    # 2. 重复 id
    from collections import Counter
    dup = {k for k, v in Counter(idx_ids).items() if k and v > 1}
    for it in items:
        if it.get("id") in dup:
            rows.append({"file": Path(it.get("rel", "")).name, "rel": it.get("rel", ""),
                         "level": "WARN", "tags": "dup-id", "id": it.get("id")})

    # 3. 磁盘题未入索引
    missing = sorted(disk_ids - idx_id_set)
    for stem in missing:
        warns.append(stem)
        rows.append({"file": stem + ".md", "level": "FAIL", "tags": "missing-index", "id": stem})

    # 4. meta 计数
    meta_count = meta.get("count")
    if meta_count is not None and meta_count != len(items):
        warns.append("meta-count")
        rows.append({"file": "meta", "level": "WARN", "tags": "meta-count",
                     "id": "meta.count=%s items=%d" % (meta_count, len(items))})

    n_fail = len([r for r in rows if r["level"] == "FAIL"])
    n_warn = len([r for r in rows if r["level"] == "WARN"])

    for r in rows:
        if r["level"] != "OK":
            print("[%s] %s  %s" % (r["level"], r["file"], r["tags"]))

    print("\n索引条目 %d / 磁盘 Q 文件 %d：FAIL %d / WARN %d" %
          (len(items), len(disk_files), n_fail, n_warn))
    if dup:
        print("重复 id %d 组：%s" % (len(dup), ", ".join(sorted(dup)[:10])))
    if missing:
        print("未入索引磁盘题 %d 个：%s" % (len(missing), ", ".join(missing[:10])))

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"index": str(index_path), "items": len(items), "disk": len(disk_files),
                       "fails": n_fail, "warns": n_warn, "dup_ids": sorted(dup),
                       "missing": missing, "rows": rows},
                      f, ensure_ascii=False, indent=2)

    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
