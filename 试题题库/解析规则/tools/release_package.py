# -*- coding: utf-8 -*-
"""阶段 B 交付打包＋安全清理（不重建索引、不 git 提交）。

打包（默认动作，只读源卷夹）：
  - 遍历卷夹全部文件（含子目录，保留相对路径；现有交付 zip 为平铺约定）；
  - 排除：`__pycache__/`、`cache/`、`backup_*/` 目录，`*.pyc`、`*.bak-*`、`*.bak`、`*_imgcheck.json`；
  - zip 名 = 卷夹目录名，落到 `--out`（默认仓库根 `dist/`）。

清理（默认 dry-run 只列清单，`--apply-clean` 才真删）：
  - 范围 A 卷夹内：`backup_*/`、`backup_png/`、`__pycache__/`、`*.pyc`、`*.bak-*`、`*.bak`、`*_imgcheck.json`；
  - 范围 B tools 下：`backup_*/`、`__pycache__/`、`*.pyc`；
  - **不动** `tools/ocr/cache/`（其内 `paper_*` 底稿 / `_*.py` 需保留，cache 整体按 2.7.5 人工处理）；
  - 只删上述匹配项，正式产物（源卷 MD/PDF、Q MD、SVG、questions.json）不在清理范围。

流程顺序（对应 Rules 4.8.3 / README 2.7）：
  release_check.py → build-index.ps1 → release_package.py（打包）→ 清理备份/缓存 → 等「同步」提交。

用法：
  python release_package.py --dir <卷夹> [--out <交付目录>]
  python release_package.py --dir <卷夹> --clean                 # 仅列出将清理的项（dry-run）
  python release_package.py --dir <卷夹> --apply-clean           # 真删备份/缓存（不含 ocr/cache）
退出码：成功 0；卷夹不存在 2；打包/清理失败 1。
"""
import argparse
import json
import os
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _find_repo_root() -> Path:
    """向上定位含 `试题题库` 的目录，取其上一级为仓库根。"""
    p = HERE
    for anc in HERE.parents:
        if (anc / "试题题库").is_dir():
            return anc
    return HERE.parents[3]


REPO_ROOT = _find_repo_root()

# 打包排除：目录名匹配 / 文件名匹配
EXCLUDE_DIR_NAMES = {"__pycache__", "cache"}
EXCLUDE_DIR_PREFIX = ("backup_",)
EXCLUDE_FILE_SUFFIX = (".pyc", ".bak")
EXCLUDE_FILE_PREFIX = (".bak-",)
EXCLUDE_FILE_EXACT = ("*_imgcheck.json",)

# 清理匹配（相对卷夹 / tools 顶层递归）
CLEAN_DIR_PREFIX = ("backup_",)
CLEAN_DIR_NAMES = {"__pycache__", "backup_png"}
CLEAN_FILE_SUFFIX = (".pyc", ".bak")
CLEAN_FILE_PREFIX = (".bak-",)


def _excluded_dir(name: str) -> bool:
    return name in EXCLUDE_DIR_NAMES or name.startswith(EXCLUDE_DIR_PREFIX)


def _excluded_file(name: str) -> bool:
    if name.endswith(EXCLUDE_FILE_SUFFIX):
        return True
    if name.startswith(EXCLUDE_FILE_PREFIX):
        return True
    if name.endswith("_imgcheck.json"):
        return True
    return False


def collect_files(vol: Path):
    """收集待打包文件，返回 (相对路径, 绝对路径) 列表。"""
    out = []
    for root, dirs, files in os.walk(vol):
        dirs[:] = [d for d in dirs if not _excluded_dir(d)]
        for f in files:
            if _excluded_file(f):
                continue
            p = Path(root) / f
            out.append((p.relative_to(vol).as_posix(), p))
    return sorted(out)


def package(vol: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / (vol.name + ".zip")
    files = collect_files(vol)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, p in files:
            z.write(p, rel)
    size = zip_path.stat().st_size
    return {"zip": str(zip_path), "files": len(files), "size_bytes": size}


def collect_clean(vol: Path):
    """收集待清理项：文件路径列表 + 空目录路径列表（dry-run 用）。"""
    files, dirs = [], []
    roots = [vol, HERE]
    for base in roots:
        if not base.exists():
            continue
        for root, dirnames, filenames in os.walk(base):
            rootp = Path(root)
            # 目录：命中即整目录记为待删（内含文件不再单独列）
            keep_dirs = []
            for d in dirnames:
                dp = rootp / d
                if d in CLEAN_DIR_NAMES or d.startswith(CLEAN_DIR_PREFIX):
                    dirs.append(dp)
                else:
                    keep_dirs.append(d)
            dirnames[:] = keep_dirs
            for f in filenames:
                if f.endswith(CLEAN_FILE_SUFFIX) or f.startswith(CLEAN_FILE_PREFIX):
                    files.append(rootp / f)
    return files, dirs


def clean(vol: Path, apply: bool) -> dict:
    files, dirs = collect_clean(vol)
    # 去重目录（父子命中只留父）
    dirs = sorted({str(d) for d in dirs})
    freed = 0
    removed = []
    if apply:
        for f in files:
            if f.exists():
                freed += f.stat().st_size
                f.unlink()
                removed.append(str(f))
        for d in sorted(dirs, key=len, reverse=True):
            dp = Path(d)
            if dp.exists():
                for sub in sorted(dp.rglob("*"), key=lambda p: len(str(p)), reverse=True):
                    if sub.is_file():
                        freed += sub.stat().st_size
                        sub.unlink()
                    else:
                        sub.rmdir()
                dp.rmdir()
                removed.append(d)
    return {"apply": apply, "files": [str(f) for f in files],
            "dirs": dirs, "removed": removed, "freed_bytes": freed}


def main():
    ap = argparse.ArgumentParser(description="阶段 B 交付打包＋安全清理（不重建索引、不提交）")
    ap.add_argument("--dir", required=True, help="卷夹绝对路径")
    ap.add_argument("--out", default=None, help="交付目录（默认仓库根 dist/）")
    ap.add_argument("--clean", action="store_true", help="列出将清理的备份/缓存（dry-run，不打包以外动作）")
    ap.add_argument("--apply-clean", action="store_true", help="真删清理项（不含 ocr/cache）")
    ap.add_argument("--json", default=None, help="可选：汇总落盘 JSON")
    a = ap.parse_args()

    vol = Path(a.dir)
    if not vol.is_dir():
        print("!! 卷夹不存在：" + str(vol))
        return 2

    out_dir = Path(a.out) if a.out else REPO_ROOT / "dist"
    result = {"volume": str(vol), "package": None, "clean": None}

    if not a.clean and not a.apply_clean:
        result["package"] = package(vol, out_dir)
        z = result["package"]
        print("打包完成：%s" % z["zip"])
        print("  文件 %d 个，%.2f MB" % (z["files"], z["size_bytes"] / 1024 / 1024))
    else:
        result["clean"] = clean(vol, a.apply_clean)
        c = result["clean"]
        verb = "已清理" if c["apply"] else "待清理（dry-run，未删除）"
        print("清理清单 %s：" % verb)
        for f in c["files"]:
            print("  文件 " + f)
        for d in c["dirs"]:
            print("  目录 " + d)
        if c["apply"]:
            print("释放 %.2f MB" % (c["freed_bytes"] / 1024 / 1024))
        else:
            print("确认无误后加 --apply-clean 真删；ocr/cache 不在本脚本清理范围。")

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
