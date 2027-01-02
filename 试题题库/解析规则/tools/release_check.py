# -*- coding: utf-8 -*-
"""阶段 B 交付前一键自检：串联四道机械闸门，汇总退出码。

步骤（固定顺序，对应 Rules 4.7 / SKILL 217-224）：
  1. check_callout.py          四段 callout 结构与折叠行        （--dir）
  2. verify_imgs.py            图片引用 / 孤儿 / 归属 / HTML 残留 （--vol）
  3. check_label_clearance.py   SVG 标签避让（默认连解析 FIG 一起扫）（--vol --all）
  4. check_geo_fig.py          几何 FIG 角弧/直角/标签归属自检   （--vol）
  5. pdf2md/pdf2md_verify.py   $ 配对 / 填空线 / 圈号 / 残留 $$ / 行尾空白（--dir）

边界：本入口**只读**，不写回 MD、不打包 zip、不重建索引、不 git 提交；
git 提交必须等用户明确「同步」授权（同 4.8.3 / 纪律）。

用法：
  python release_check.py --dir <试卷文件夹>
  python release_check.py --dir <试卷文件夹> --skip callout,verify_imgs
  python release_check.py --dir <试卷文件夹> --json out.json
退出码：全部闸门 0 退出 0；任一闸门非 0 退出 1；无 --dir 退出 2。
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PDF2MD = os.path.join(HERE, "pdf2md")
PY = sys.executable

# 闸门名 -> (脚本相对路径, 参数构造函数)
def steps_for(vol):
    return [
        ("callout", os.path.join(HERE, "check_callout.py"),
         ["--dir", vol]),
        ("verify_imgs", os.path.join(HERE, "verify_imgs.py"),
         ["--vol", vol]),
        ("label_clearance", os.path.join(HERE, "check_label_clearance.py"),
         ["--vol", vol, "--all"]),
        ("geo_fig", os.path.join(HERE, "check_geo_fig.py"),
         ["--vol", vol]),
        ("md_verify", os.path.join(PDF2MD, "pdf2md_verify.py"),
         ["--dir", vol]),
        ("answers", os.path.join(HERE, "check_answers.py"),
         ["--dir", vol]),
        ("frontmatter", os.path.join(HERE, "check_frontmatter.py"),
         ["--dir", vol]),
    ]


def run(script, args):
    cmd = [PY, script] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()


def summarize(out):
    """优先抓结论行（扫描/合计/0 个问题），否则取最后一行非空。"""
    if not out:
        return ""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    for ln in lines:
        if any(k in ln for k in ("扫描卷夹", "合计", "个问题", "问题 0", "问题 ", "Q 文件", "FAIL")):
            return ln
    return lines[-1] if lines else ""


def main():
    ap = argparse.ArgumentParser(description="阶段 B 交付前四闸门一键自检（只读）")
    ap.add_argument("--dir", required=True, help="卷夹绝对路径")
    ap.add_argument("--skip", default="", help="逗号分隔跳过的闸门名：callout/verify_imgs/label_clearance/geo_fig/md_verify")
    ap.add_argument("--json", default=None, help="可选：汇总结果落盘为 JSON")
    args = ap.parse_args()

    vol = args.dir
    if not os.path.isdir(vol):
        print("!! 卷夹不存在：" + vol)
        return 2

    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    results = []
    overall = 0

    for name, script, argv in steps_for(vol):
        if name in skip:
            results.append({"gate": name, "exit": "skipped", "ok": None, "summary": "已跳过"})
            print("--- %s (skipped) ---" % name)
            continue
        code, out, err = run(script, argv)
        ok = (code == 0)
        overall = overall or (0 if ok else 1)
        # 摘要取最后一行（各闸门结论行），便于汇总
        summary = summarize(out)
        results.append({"gate": name, "exit": code, "ok": ok, "summary": summary})
        print("--- %s (exit=%d) ---" % (name, code))
        if out:
            print(out)
        if err:
            print(err)

    print("\n=== 交付自检汇总 ===")
    for r in results:
        flag = "OK" if r["ok"] else ("SKIP" if r["ok"] is None else "FAIL")
        print("  [%s] %s : %s" % (flag, r["gate"], r["summary"]))

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"volume": vol, "overall": overall, "results": results},
                      f, ensure_ascii=False, indent=2)
        print("汇总已写入 " + args.json)

    return overall


if __name__ == "__main__":
    sys.exit(main())
