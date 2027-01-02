# -*- coding: utf-8 -*-
"""阶段 B 交付打包＋安全清理（不重建索引、不 git 提交）。

打包（默认动作，只读源卷夹）：
  - 遍历卷夹全部文件（含子目录，保留相对路径；现有交付 zip 为平铺约定）；
  - 排除：`__pycache__/`、`cache/`、`backup_*/` 目录，`*.pyc`、`*.bak-*`、`*.bak`、`*_imgcheck.json`；
  - zip 名 = 卷夹目录名，落到 `--out`（默认 `试题题库/【待处理】/【临时工作区】/<卷名>/交付包/`，不进仓库根目录）。

清理（默认 dry-run 只列清单，`--apply-clean` 才真送回收站）：
  - 范围 A 卷夹内：`backup_*/`、`backup_png/`、`__pycache__/`、`*.pyc`、`*.bak-*`、`*.bak`、`*_imgcheck.json`；
  - 范围 B tools 下：`backup_*/`、`__pycache__/`、`*.pyc`；
  - **不动** `tools/ocr/cache/`（其内 `paper_*` 底稿 / `_*.py` 需保留，cache 整体按 2.7.5 人工处理）；
  - 删除方式＝送 Windows 回收站（可恢复，不彻底抹除），走 PowerShell VB FileIO，不引入第三方 Python 依赖；
  - 只删上述匹配项，正式产物（源卷 MD/PDF、Q MD、SVG、questions.json）不在清理范围。

流程顺序（对应 Rules 4.8.3 / README 2.7）：
  release_check.py → build-index.ps1 → release_package.py（打包）→ 清理备份/缓存 → 等「同步」提交。

用法：
  python release_package.py --dir <试卷文件夹> [--out <交付目录>]   # 默认输出到本卷临时工作区/交付包
  python release_package.py --dir <试卷文件夹> --clean                 # 仅列出将清理的项（dry-run）
  python release_package.py --dir <试卷文件夹> --apply-clean           # 清理项送回收站（不含 ocr/cache）
退出码：成功 0；卷夹不存在 2；打包/清理失败 1。
"""
import argparse
import base64
import json
import os
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _recycle_path(p: Path, is_dir: bool) -> None:
    """把文件/整目录送 Windows 回收站（可恢复，不彻底抹除）。

    走 PowerShell + VB FileIO（SendToRecycleBin），不引入 Python 第三方依赖；
    脚本以 UTF-16LE base64（EncodedCommand）传递，避免中文路径命令行编码问题。
    """
    method = "DeleteDirectory" if is_dir else "DeleteFile"
    safe = str(p).replace("'", "''")
    script = (
        "Add-Type -AssemblyName Microsoft.VisualBasic; "
        f"[Microsoft.VisualBasic.FileIO.FileSystem]::{method}("
        f"'{safe}','OnlyErrorDialogs','SendToRecycleBin')"
    )
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
        check=False, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise OSError(f"送回收站失败：{p}\n{proc.stderr}")


def _find_repo_root() -> Path:
    """向上定位含 `试题题库` 的目录，取其上一级为仓库根。"""
    p = HERE
    for anc in HERE.parents:
        if (anc / "试题题库").is_dir():
            return anc
    return HERE.parents[3]


REPO_ROOT = _find_repo_root()

# 临时工作区内定稿产物目录的约定名（其上级目录名才是卷名）
VOL_DIR_NAME = "卷夹"

# 打包排除：目录名匹配 / 文件名匹配
EXCLUDE_DIR_NAMES = {"__pycache__", "cache"}
EXCLUDE_DIR_PREFIX = ("backup_",)
EXCLUDE_FILE_SUFFIX = (".pyc", ".bak")
EXCLUDE_FILE_PREFIX = (".bak-",)
EXCLUDE_FILE_EXACT = ("*_imgcheck.json",)

# 清理匹配
# 范围 A：试卷文件夹内——目录 backup_*/、__pycache__/、backup_png/；文件 .pyc/.bak/.bak-/_imgcheck.json
CLEAN_DIR_PREFIX = ("backup_",)
CLEAN_DIR_NAMES = {"__pycache__", "backup_png"}
CLEAN_FILE_SUFFIX = (".pyc", ".bak")
CLEAN_FILE_PREFIX = (".bak-",)
# 范围 B：tools 下——目录 backup_*/、__pycache__/；仅 .pyc；**保留 *.bak 回滚副本**
CLEAN_TOOLS_DIR_PREFIX = ("backup_",)
CLEAN_TOOLS_DIR_NAMES = {"__pycache__"}
CLEAN_TOOLS_FILE_SUFFIX = (".pyc",)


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


def package(vol: Path, out_dir: Path, vol_name: str = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_name = (vol_name or vol.name) + ".zip"
    zip_path = out_dir / zip_name
    files = collect_files(vol)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, p in files:
            z.write(p, rel)
    size = zip_path.stat().st_size
    return {"zip": str(zip_path), "files": len(files), "size_bytes": size}


def collect_clean(vol: Path):
    """收集待清理项：文件路径列表 + 目录路径列表（dry-run 用）。

    范围 A（试卷文件夹内）：backup_*/、__pycache__/、backup_png/；.pyc/.bak/.bak-/_imgcheck.json。
    范围 B（tools 下）：backup_*/、__pycache__/；仅 .pyc；保留 *.bak 回滚副本与 OCR cache。
    """
    files, dirs = [], []

    # 范围 A：试卷文件夹
    if vol.exists():
        for root, dirnames, filenames in os.walk(vol):
            rootp = Path(root)
            keep_dirs = []
            for d in dirnames:
                dp = rootp / d
                if d in CLEAN_DIR_NAMES or d.startswith(CLEAN_DIR_PREFIX):
                    dirs.append(dp)
                else:
                    keep_dirs.append(d)
            dirnames[:] = keep_dirs
            for f in filenames:
                if (f.endswith(CLEAN_FILE_SUFFIX) or f.startswith(CLEAN_FILE_PREFIX)
                        or f.endswith("_imgcheck.json")):
                    files.append(rootp / f)

    # 范围 B：tools 目录（保留 *.bak；ocr/cache 由 walk 过滤逻辑见下）
    if HERE.exists():
        for root, dirnames, filenames in os.walk(HERE):
            rootp = Path(root)
            keep_dirs = []
            for d in dirnames:
                dp = rootp / d
                if d in CLEAN_TOOLS_DIR_NAMES or d.startswith(CLEAN_TOOLS_DIR_PREFIX):
                    dirs.append(dp)
                else:
                    keep_dirs.append(d)
            # 不进入 OCR cache 子树
            dirnames[:] = [d for d in keep_dirs if d != "cache"]
            for f in filenames:
                if f.endswith(CLEAN_TOOLS_FILE_SUFFIX):
                    files.append(rootp / f)
    return files, dirs


def clean(vol: Path, apply: bool) -> dict:
    files, dirs = collect_clean(vol)
    # 去重目录（父子命中只留父）
    dirs = sorted({str(d) for d in dirs})
    freed = 0
    removed = []
    recycle_errors = []
    if apply:
        for f in files:
            if f.exists():
                freed += f.stat().st_size
                try:
                    _recycle_path(f, is_dir=False)
                    removed.append(str(f))
                except Exception as e:  # noqa: BLE001 - 汇总后统一退出码 1
                    recycle_errors.append(str(e))
        for d in sorted(dirs, key=len, reverse=True):
            dp = Path(d)
            if dp.exists():
                for sub in dp.rglob("*"):
                    if sub.is_file():
                        freed += sub.stat().st_size
                try:
                    _recycle_path(dp, is_dir=True)
                    removed.append(d)
                except Exception as e:  # noqa: BLE001
                    recycle_errors.append(str(e))
    return {"apply": apply, "files": [str(f) for f in files],
            "dirs": dirs, "removed": removed, "freed_bytes": freed,
            "recycle_errors": recycle_errors}


def main():
    ap = argparse.ArgumentParser(description="阶段 B 交付打包＋安全清理（不重建索引、不提交）")
    ap.add_argument("--dir", required=True, help="试卷文件夹绝对路径")
    ap.add_argument("--out", default=None, help="交付目录（默认本卷临时工作区/交付包/，不进仓库根）")
    ap.add_argument("--clean", action="store_true", help="列出将清理的备份/缓存（dry-run，不打包以外动作）")
    ap.add_argument("--apply-clean", action="store_true", help="把清理项送回收站（可恢复，不含 ocr/cache）")
    ap.add_argument("--json", default=None, help="可选：汇总落盘 JSON")
    a = ap.parse_args()

    vol = Path(a.dir)
    if not vol.is_dir():
        print("!! 卷夹不存在：" + str(vol))
        return 2

    if vol.name == VOL_DIR_NAME:
        vol_name = vol.parent.name
        deliver_root = vol.parent
    else:
        vol_name = vol.name
        deliver_root = vol
    out_dir = Path(a.out) if a.out else deliver_root / "交付包"
    result = {"volume": str(vol), "package": None, "clean": None}

    if not a.clean and not a.apply_clean:
        result["package"] = package(vol, out_dir, vol_name)
        z = result["package"]
        print("打包完成：%s" % z["zip"])
        print("  文件 %d 个，%.2f MB" % (z["files"], z["size_bytes"] / 1024 / 1024))
    else:
        result["clean"] = clean(vol, a.apply_clean)
        c = result["clean"]
        verb = "已送回收站" if c["apply"] else "待清理（dry-run，未删除）"
        print("清理清单 %s：" % verb)
        for f in c["files"]:
            print("  文件 " + f)
        for d in c["dirs"]:
            print("  目录 " + d)
        if c["apply"]:
            print("回收 %.2f MB（可在回收站恢复）" % (c["freed_bytes"] / 1024 / 1024))
            if c["recycle_errors"]:
                for e in c["recycle_errors"]:
                    print("!! " + e)
                if a.json:
                    with open(a.json, "w", encoding="utf-8") as f:
                        json.dump(result, f, ensure_ascii=False, indent=2)
                return 1
        else:
            print("确认无误后加 --apply-clean 送回收站；ocr/cache 不在本脚本清理范围。")

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
