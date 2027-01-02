# -*- coding: utf-8 -*-
"""
PaddleOCR 云 API（AI Studio 免费通道）批量识别 —— 输出兼容 fidelity_check.py 的 pNN.txt。

定位（与现有流水线的关系）
------------------------
- 本脚本是 tools/ocr_win.ps1（Windows 内置 OCR）的「更强引擎替代/补充」，只负责出字符级底稿。
- 输出 OutDir/p01.txt、p02.txt ...（每行一条文本），fidelity_check.py --ocr 可直接读取，无需改下游。
- OCR 只出底稿，不直接定稿；题干仍须按【Rules-数理化试卷】4.8 逐字校对 + fidelity_check 达标。
- PDF 有文本层时不要走 OCR（见 Rules 4.8.1，改用 fidelity_text.py）；本脚本面向扫描件/图片页。

两种输入
--------
1) 页图目录（推荐，绕开云端 PDF 默认仅前 10 页的限制）：
   python ocr_paddle.py -InDir <页图目录> -OutDir <ocr目录>
2) 单个 PDF（本地用 PyMuPDF 按 dpi 渲染成页图后逐页提交）：
   python ocr_paddle.py --pdf 卷.pdf -OutDir <ocr目录> [--dpi 220]

凭证（二选一，优先环境变量）
----------------------------
- 环境变量 PADDLEOCR_ACCESS_TOKEN / PADDLEOCR_API_URL；
- 或同目录 config.ocr.json（复制 config.ocr.example.json 后填写；该文件已被 .gitignore 忽略）。
  token 在 https://aistudio.baidu.com/account/accessToken 获取；
  API_URL 在 https://aistudio.baidu.com/paddleocr/task 选模型后于「API 调用示例」复制（URL 与 token 必须匹配）。

两种后端（按 config.provider 分流）
----------------------------------
- aistudio-rest（同步 REST）：POST 模型对应的 /ocr 地址，JSON base64 直接返回 result。
- aistudio-async-jobs（异步 jobs）：POST /api/v2/ocr/jobs（multipart：model + optionalPayload + file）
  → 取 data.jobId → 轮询 GET /jobs/{jobId} 至 done → 下载 resultUrl.jsonUrl 解析结果。
  异步后端需在 config.model 填模型名（PP-OCRv5 / PP-OCRv6）。

其它
----
- --check        只做本地配置/依赖体检，不发网络请求；
- --check-live   发一次最小真实请求验证 token/API_URL/配额（会消耗极少量额度）；
- --no-cache     跳过本地缓存；并发数、超时、渲染 dpi 见 config.ocr.json。

仅依赖 Python 标准库（urllib/base64/json/hashlib/concurrent.futures）；
--pdf 渲染需要 pymupdf（tools 环境已装）。
"""

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = os.path.join(SCRIPT_DIR, "config.ocr.json")
IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")

DEFAULT_CFG = {
    "provider": "aistudio-rest",   # aistudio-rest=同步 REST；aistudio-async-jobs=异步 jobs（提交→轮询→下载）
    "token": "",
    "api_url": "",
    "model": "PP-OCRv6",           # 异步 jobs 后端必填：提交表单的 model 字段（PP-OCRv5/PP-OCRv6）
    "mode": "ocr",                 # ocr=文字行（fidelity 底稿）；document 预留（换控制台对应 API_URL）
    "request_timeout": 120,
    "poll_timeout": 600,           # 异步 jobs：单任务最长排队/处理等待秒数
    "poll_interval": 3,            # 异步 jobs：轮询间隔秒数
    "concurrency": 2,              # 免费额度 QPS 未知，保守 2；稳定后可调 3-4
    "render_dpi": 220,
    "cache": True,
    "cache_dir": "cache",
    "out_json": True,
    "out_md": True,
    "use_doc_orientation_classify": True,
    "use_doc_unwarping": False,
    "use_textline_orientation": True,
    "visualize": False,
}


class OCRError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# 配置
# --------------------------------------------------------------------------- #
def load_config(config_path):
    cfg = dict(DEFAULT_CFG)
    path = config_path or DEFAULT_CONFIG
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                user = json.load(fh)
            for k, v in user.items():
                if not k.startswith("_"):
                    cfg[k] = v
        except Exception as e:
            raise OCRError("配置文件解析失败 %s：%s" % (path, e))
    # 环境变量优先（便于 CI / 不落地密钥）
    env_token = os.environ.get("PADDLEOCR_ACCESS_TOKEN")
    env_url = os.environ.get("PADDLEOCR_API_URL")
    if env_token:
        cfg["token"] = env_token.strip()
    if env_url:
        cfg["api_url"] = env_url.strip()
    # 相对路径的 cache_dir 相对脚本目录解析，避免从别的 cwd 运行时写错位置
    if not os.path.isabs(cfg["cache_dir"]):
        cfg["cache_dir"] = os.path.join(SCRIPT_DIR, cfg["cache_dir"])
    return cfg, path


def mask_secret(s):
    if not s:
        return "<未配置>"
    s = str(s)
    if len(s) <= 8:
        return "****"
    return s[:4] + "…" + s[-4:] + "（len=%d）" % len(s)


# --------------------------------------------------------------------------- #
# 输入收集
# --------------------------------------------------------------------------- #
def natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def page_no_from_name(name, fallback):
    nums = re.findall(r"\d+", os.path.splitext(os.path.basename(name))[0])
    return int(nums[-1]) if nums else fallback


def find_images(in_dir):
    if not os.path.isdir(in_dir):
        raise OCRError("InDir 不是目录：%s" % in_dir)
    files = [
        os.path.join(in_dir, f)
        for f in os.listdir(in_dir)
        if f.lower().endswith(IMG_EXTS) and os.path.isfile(os.path.join(in_dir, f))
    ]
    files.sort(key=lambda p: natural_key(os.path.basename(p)))
    return files


def render_pdf_pages(pdf_path, dpi, cache_dir):
    """用 PyMuPDF 把 PDF 每页渲染成 PNG 字节，返回 [(page_no, png_bytes)]。"""
    try:
        import pymupdf as fitz  # PyMuPDF
    except ImportError:
        raise OCRError("读取 PDF 需要 pymupdf：python -m pip install pymupdf")
    if not os.path.isfile(pdf_path):
        raise OCRError("PDF 不存在：%s" % pdf_path)
    os.makedirs(cache_dir, exist_ok=True)
    h = hashlib.sha256(open(pdf_path, "rb").read()).hexdigest()[:12]
    render_dir = os.path.join(cache_dir, "render", h)
    os.makedirs(render_dir, exist_ok=True)
    doc = fitz.open(pdf_path)
    pages = []
    try:
        for i, page in enumerate(doc, 1):
            out_png = os.path.join(render_dir, "p%02d.png" % i)
            if os.path.isfile(out_png):
                data = open(out_png, "rb").read()
            else:
                pix = page.get_pixmap(dpi=dpi)
                data = pix.tobytes("png")
                with open(out_png, "wb") as fh:
                    fh.write(data)
            pages.append((i, data))
    finally:
        doc.close()
    return pages


# --------------------------------------------------------------------------- #
# 云端 REST 调用（标准库 urllib，零第三方依赖）
# --------------------------------------------------------------------------- #
def call_ocr_rest(api_url, token, img_bytes, opts, timeout, retries=3):
    payload = {
        "file": base64.b64encode(img_bytes).decode("ascii"),
        "fileType": 1,  # 图像；PDF 已在本地渲染成页图
        "useDocOrientationClassify": bool(opts.get("use_doc_orientation_classify", True)),
        "useDocUnwarping": bool(opts.get("use_doc_unwarping", False)),
        "useTextlineOrientation": bool(opts.get("use_textline_orientation", True)),
        "visualize": bool(opts.get("visualize", False)),
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": "token %s" % token,
        "Content-Type": "application/json",
    }
    last_err = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(api_url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
            data = json.loads(raw)
            if data.get("errorCode", 0) not in (0, None):
                code = data.get("errorCode")
                msg = data.get("errorMsg", "")
                # 429 配额 / 403 鉴权 / 422 参数 / 413 过大：不重试
                if code in (403, 413, 422, 429):
                    raise OCRError(_hint_http(code, msg))
                raise OCRError("云端返回错误 errorCode=%s %s" % (code, msg))
            return data.get("result", {}) or {}
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            last_err = OCRError(_hint_http(e.code, err_body))
            if e.code in (403, 413, 422, 429):
                raise last_err
            # 500/503/504 等可重试
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise last_err
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last_err = OCRError("网络错误：%s" % e)
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise last_err
    raise last_err or OCRError("调用失败")


def is_async_jobs(provider):
    return "jobs" in (provider or "").lower() or "async" in (provider or "").lower()


def _multipart_body(fields, filename, data):
    """构造 multipart/form-data 表单：fields=[(name, str)]，data=文件字节。返回 (body, content_type)。"""
    boundary = "----ocr" + uuid.uuid4().hex
    parts = []
    for name, val in fields:
        parts.append(
            ("--" + boundary + '\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (name, val)).encode("utf-8")
        )
    parts.append(
        ("--" + boundary + '\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
         "Content-Type: image/png\r\n\r\n" % filename).encode("utf-8")
    )
    parts.append(data)
    parts.append(b"\r\n")
    parts.append(("--" + boundary + "--\r\n").encode("utf-8"))
    return b"".join(parts), "multipart/form-data; boundary=" + boundary


def _job_optional_payload(opts):
    return json.dumps({
        "useDocOrientationClassify": bool(opts.get("use_doc_orientation_classify", True)),
        "useDocUnwarping": bool(opts.get("use_doc_unwarping", False)),
        "useTextlineOrientation": bool(opts.get("use_textline_orientation", True)),
        "visualize": bool(opts.get("visualize", False)),
    }, ensure_ascii=False)


def call_ocr_jobs(api_url, token, img_bytes, opts, model, timeout, poll_timeout, poll_interval, retries=3):
    """异步 jobs 后端：multipart 提交 → 取 jobId → 轮询 state → 下载 resultUrl.jsonUrl → 返回 result dict。"""
    base = api_url.rstrip("/")
    last_err = None
    for attempt in range(1, retries + 1):
        job_id = None
        try:
            body, ct = _multipart_body(
                [("model", model or "PP-OCRv6"),
                 ("optionalPayload", _job_optional_payload(opts))],
                "page.png", img_bytes,
            )
        except Exception as e:
            raise OCRError("构造异步请求失败：%s" % e)

        # 1) 提交任务
        req = urllib.request.Request(
            base, data=body, method="POST",
            headers={"Authorization": "Bearer %s" % token, "Content-Type": ct})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                sub = json.loads(resp.read().decode("utf-8"))
            code = sub.get("code", sub.get("errorCode", 0))
            if code not in (0, None):
                msg = sub.get("msg") or sub.get("errorMsg", "")
                if code == 10007:
                    raise OCRError("异步模型名错误：%s（config.model 填 PP-OCRv5 / PP-OCRv6）" % msg)
                raise OCRError("异步提交失败 code=%s %s" % (code, msg))
            job_id = (sub.get("data") or {}).get("jobId")
            if not job_id:
                raise OCRError("异步响应缺少 jobId：%s" % json.dumps(sub, ensure_ascii=False)[:300])
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            last_err = OCRError(_hint_http(e.code, err_body))
            if e.code in (403, 413, 422, 429):
                raise last_err
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise last_err
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last_err = OCRError("网络错误：%s" % e)
            if attempt < retries:
                time.sleep(2 * attempt)
                continue
            raise last_err

        # 2) 轮询任务状态
        deadline = time.time() + poll_timeout
        while time.time() < deadline:
            time.sleep(poll_interval)
            g = urllib.request.Request(
                base + "/" + str(job_id),
                headers={"Authorization": "Bearer %s" % token})
            with urllib.request.urlopen(g, timeout=timeout) as resp:
                meta = json.loads(resp.read().decode("utf-8"))
            d = meta.get("data") or {}
            state = d.get("state")
            if state in ("done", "success"):
                json_url = (d.get("resultUrl") or {}).get("jsonUrl")
                if not json_url:
                    raise OCRError("任务 done 但缺少 resultUrl.jsonUrl")
                raw = urllib.request.urlopen(json_url, timeout=timeout).read().decode("utf-8", "replace")
                try:
                    obj = json.loads(raw)
                except ValueError:
                    lines = [ln for ln in raw.splitlines() if ln.strip()]
                    obj = json.loads(lines[0]) if lines else {}
                return obj.get("result", {}) or {}
            if state == "failed":
                raise OCRError("异步任务失败：%s" % json.dumps(d, ensure_ascii=False)[:300])
            # pending / running 继续轮询
        raise OCRError("异步任务轮询超时（%ds）：jobId=%s" % (poll_timeout, job_id))
    raise last_err or OCRError("异步调用失败")


def _hint_http(code, msg):
    tips = {
        403: "Token 错误或 API_URL 与 Token 不匹配（请到 aistudio.baidu.com/paddleocr/task 重新复制该模型的 API_URL）",
        413: "请求体过大：请减小图片分辨率/体积，或改用页图逐张提交",
        422: "参数无效：核对 fileType 与可选字段，错误详情：%s" % msg,
        429: "超出当日该模型 20000 页配额（或触发限流）：换模型/次日再试，或在控制台申请提额",
        500: "云端内部错误，可稍后重试；持续出现请联系官方",
        503: "服务繁忙（请求过多），已自动重试；仍失败请降低 concurrency",
        504: "网关超时，已自动重试；可降低单图分辨率或改用页图",
    }
    return "HTTP %s：%s" % (code, tips.get(code, msg or "请查看官方错误码文档"))


# --------------------------------------------------------------------------- #
# 结果提取（兼容 PP-OCRv5/v6 的 prunedResult.rec_texts，以及 Structure/VL 的 markdown）
# --------------------------------------------------------------------------- #
def _find_key(obj, target, out, depth=0):
    if depth > 8:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == target and isinstance(v, list):
                out.append(v)
            _find_key(v, target, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _find_key(v, target, out, depth + 1)


def extract_text(result):
    lines, md = [], []
    for item in result.get("ocrResults", []) or []:
        if not isinstance(item, dict):
            continue
        pr = item.get("prunedResult")
        if not isinstance(pr, dict):
            pr = {}

        rt = pr.get("rec_texts")
        if isinstance(rt, list) and rt:
            for t in rt:
                if isinstance(t, str) and t.strip():
                    lines.append(t.strip())
                elif isinstance(t, dict):
                    v = t.get("text") or t.get("rec_text")
                    if v and str(v).strip():
                        lines.append(str(v).strip())

        if not lines:
            for k in ("texts", "rec_text", "text"):
                v = pr.get(k)
                if isinstance(v, list) and v:
                    for t in v:
                        if isinstance(t, str) and t.strip():
                            lines.append(t.strip())
                elif isinstance(v, str) and v.strip():
                    lines.extend(x.strip() for x in v.splitlines() if x.strip())

        if not lines:
            found = []
            _find_key(pr, "rec_texts", found)
            for seq in found:
                for t in seq:
                    if isinstance(t, str) and t.strip():
                        lines.append(t.strip())

        for k in ("markdown", "md"):
            v = pr.get(k)
            if v is None:
                v = item.get(k)
            if isinstance(v, dict):
                v = v.get("text")
            if isinstance(v, str) and v.strip():
                md.append(v.strip())

    seen, uniq = set(), []
    for ln in lines:
        if ln not in seen:
            seen.add(ln)
            uniq.append(ln)
    return uniq, "\n\n".join(md)


# --------------------------------------------------------------------------- #
# 缓存
# --------------------------------------------------------------------------- #
def cache_key(img_bytes, cfg, opts):
    h = hashlib.sha256()
    h.update(img_bytes)
    h.update(b"|")
    h.update((cfg.get("api_url", "") or "").encode("utf-8"))
    h.update(b"|")
    h.update((cfg.get("provider", "") or "").encode("utf-8"))
    h.update(b"|")
    h.update((cfg.get("model", "") or "").encode("utf-8"))
    h.update(b"|")
    h.update((cfg.get("mode", "") or "").encode("utf-8"))
    h.update(b"|")
    h.update(json.dumps(opts, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return h.hexdigest()[:20]


def cache_path(cache_dir, key):
    return os.path.join(cache_dir, key + ".json")


def read_cache(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def write_cache(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# --------------------------------------------------------------------------- #
# 单页处理 + 输出
# --------------------------------------------------------------------------- #
def process_page(page_no, img_bytes, cfg, opts, use_cache):
    key = cache_key(img_bytes, cfg, opts)
    cpath = cache_path(cfg["cache_dir"], key) if cfg.get("cache") else None
    if use_cache and cpath and os.path.isfile(cpath):
        cached = read_cache(cpath)
        if cached and "lines" in cached:
            return page_no, cached["lines"], cached.get("markdown", ""), cached.get("raw"), True, None

    if is_async_jobs(cfg.get("provider")):
        result = call_ocr_jobs(
            cfg["api_url"], cfg["token"], img_bytes, opts,
            cfg.get("model", "PP-OCRv6"), cfg["request_timeout"],
            cfg.get("poll_timeout", 600), cfg.get("poll_interval", 3))
    else:
        result = call_ocr_rest(cfg["api_url"], cfg["token"], img_bytes, opts, cfg["request_timeout"])
    lines, markdown = extract_text(result)

    if use_cache and cpath:
        write_cache(cpath, {
            "page": page_no,
            "lines": lines,
            "markdown": markdown,
            "raw": result,
            "cached_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
    return page_no, lines, markdown, result, False, None


def write_page_outputs(out_dir, page_no, lines, markdown, raw, cfg):
    os.makedirs(out_dir, exist_ok=True)
    base = "p%02d" % page_no
    txt_path = os.path.join(out_dir, base + ".txt")
    with open(txt_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
        if lines:
            fh.write("\n")
    if cfg.get("out_json"):
        with open(os.path.join(out_dir, base + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"page": page_no, "lines": lines, "markdown": markdown, "raw": raw},
                      fh, ensure_ascii=False, indent=2)
    if cfg.get("out_md") and markdown:
        with open(os.path.join(out_dir, base + ".md"), "w", encoding="utf-8") as fh:
            fh.write(markdown + "\n")
    return txt_path


# --------------------------------------------------------------------------- #
# 体检
# --------------------------------------------------------------------------- #
def cmd_check(cfg, config_path):
    print("== PaddleOCR 云 API 本地体检 ==")
    print("脚本目录      :", SCRIPT_DIR)
    print("配置文件      :", config_path, "（存在）" if os.path.isfile(config_path) else "（不存在，将使用默认值/环境变量）")
    print("provider      :", cfg.get("provider"))
    print("model         :", cfg.get("model"))
    print("token         :", mask_secret(cfg.get("token")))
    print("api_url       :", (cfg.get("api_url") or "<未配置>"))
    print("mode          :", cfg.get("mode"))
    print("concurrency   :", cfg.get("concurrency"), " request_timeout=", cfg.get("request_timeout"))
    print("render_dpi    :", cfg.get("render_dpi"))
    print("cache         :", cfg.get("cache"), "->", cfg.get("cache_dir"))
    try:
        import pymupdf as fitz  # noqa: F401
        print("pymupdf       : 已安装（可处理 --pdf）")
    except ImportError:
        print("pymupdf       : 未安装（仅页图目录输入可用；--pdf 需 python -m pip install pymupdf）")
    ok = bool(cfg.get("token") and cfg.get("api_url"))
    if ok:
        print("[OK] 凭证与 API_URL 已配置，可运行 --check-live 做真实连通测试。")
        return 0
    print("[缺失] 请复制 config.ocr.example.json 为 config.ocr.json 并填写 token/api_url，")
    print("       或设置环境变量 PADDLEOCR_ACCESS_TOKEN / PADDLEOCR_API_URL。")
    print("       token 获取：https://aistudio.baidu.com/account/accessToken")
    print("       API_URL  ：https://aistudio.baidu.com/paddleocr/task （选模型 -> API 调用示例）")
    return 2


def cmd_check_live(cfg, in_dir):
    if not (cfg.get("token") and cfg.get("api_url")):
        print("[!] 缺少 token 或 api_url，先运行 --check 按提示配置。")
        return 2
    img_bytes = None
    if in_dir:
        imgs = find_images(in_dir)
        if imgs:
            img_bytes = open(imgs[0], "rb").read()
            print("使用测试图：", imgs[0])
    if img_bytes is None:
        try:
            import pymupdf as fitz
            doc = fitz.open()
            page = doc.new_page(width=320, height=140)
            page.insert_text((24, 70), "PaddleOCR check 123", fontsize=22)
            img_bytes = page.get_pixmap(dpi=150).tobytes("png")
            doc.close()
            print("使用内置生成测试图（无 InDir）。")
        except Exception as e:
            print("[!] 无法生成测试图（需要 pymupdf 或提供 -InDir）：", e)
            return 2
    opts = {k: cfg.get(k) for k in
            ("use_doc_orientation_classify", "use_doc_unwarping", "use_textline_orientation", "visualize")}
    try:
        if is_async_jobs(cfg.get("provider")):
            result = call_ocr_jobs(
                cfg["api_url"], cfg["token"], img_bytes, opts,
                cfg.get("model", "PP-OCRv6"), cfg["request_timeout"],
                cfg.get("poll_timeout", 600), cfg.get("poll_interval", 3))
        else:
            result = call_ocr_rest(cfg["api_url"], cfg["token"], img_bytes, opts, cfg["request_timeout"])
        lines, md = extract_text(result)
        print("[OK] 云端连通，errorCode=0；识别行数=%d，markdown=%s" % (len(lines), "有" if md else "无"))
        for ln in lines[:10]:
            print("   |", ln)
        return 0
    except OCRError as e:
        print("[失败]", e)
        return 1


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="PaddleOCR 云 API 批量识别 -> pNN.txt（兼容 fidelity_check）")
    ap.add_argument("--InDir", "-InDir", dest="in_dir", default="", help="页图目录（png/jpg/...）")
    ap.add_argument("--OutDir", "-OutDir", dest="out_dir", default="", help="OCR 文本输出目录")
    ap.add_argument("--pdf", dest="pdf", default="", help="单个 PDF（本地渲染成页图后提交）")
    ap.add_argument("--dpi", dest="dpi", type=int, default=0, help="PDF 渲染 dpi，默认读 config.render_dpi")
    ap.add_argument("--config", dest="config", default="", help="配置文件路径，默认 tools/ocr/config.ocr.json")
    ap.add_argument("--mode", dest="mode", default="", choices=["ocr", "document"], help="覆盖 config.mode")
    ap.add_argument("--concurrency", dest="concurrency", type=int, default=0, help="并发数，覆盖 config")
    ap.add_argument("--no-cache", dest="no_cache", action="store_true", help="跳过缓存读写")
    ap.add_argument("--check", dest="check", action="store_true", help="只做本地体检，不发请求")
    ap.add_argument("--check-live", dest="check_live", action="store_true", help="发一次最小真实请求验证")
    args = ap.parse_args()

    cfg, config_path = load_config(args.config or None)
    if args.mode:
        cfg["mode"] = args.mode
    if args.concurrency > 0:
        cfg["concurrency"] = args.concurrency
    dpi = args.dpi or cfg.get("render_dpi", 220)

    if args.check:
        return cmd_check(cfg, config_path)
    if args.check_live:
        return cmd_check_live(cfg, args.in_dir or "")

    if not args.out_dir:
        print("[!] 批量识别必须提供 -OutDir；或先用 --check 体检。")
        return 2
    if not (args.in_dir or args.pdf):
        print("[!] 请提供 -InDir 页图目录或 --pdf 文件。")
        return 2
    if not (cfg.get("token") and cfg.get("api_url")):
        print("[!] 缺少 token/api_url，先运行 --check 按提示配置。")
        return 2

    # 收集页：[(page_no, img_bytes)]
    pages = []
    if args.pdf:
        pages = render_pdf_pages(args.pdf, dpi, cfg["cache_dir"])
        print("PDF 渲染完成：%d 页（dpi=%d）" % (len(pages), dpi))
    else:
        imgs = find_images(args.in_dir)
        if not imgs:
            print("[!] InDir 下没有图片：", args.in_dir)
            return 2
        for i, p in enumerate(imgs, 1):
            pages.append((page_no_from_name(p, i), open(p, "rb").read()))
        print("页图目录：%d 张" % len(pages))

    opts = {k: cfg.get(k) for k in
            ("use_doc_orientation_classify", "use_doc_unwarping", "use_textline_orientation", "visualize")}
    use_cache = cfg.get("cache", True) and not args.no_cache
    os.makedirs(cfg["cache_dir"], exist_ok=True)

    results = {}
    failures = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, int(cfg.get("concurrency", 2)))) as ex:
        futs = {
            ex.submit(process_page, no, data, cfg, opts, use_cache): no
            for no, data in pages
        }
        for fut in as_completed(futs):
            no = futs[fut]
            try:
                pno, lines, md, raw, from_cache, _ = fut.result()
                results[pno] = (lines, md, raw)
                tag = "缓存" if from_cache else "云端"
                print("[%s] p%02d 行数=%d" % (tag, pno, len(lines)))
            except Exception as e:
                failures.append((no, str(e)))
                print("[失败] p%02d：%s" % (no, e))

    for no in sorted(results):
        lines, md, raw = results[no]
        write_page_outputs(args.out_dir, no, lines, md, raw, cfg)

    print("-" * 60)
    print("完成：成功 %d 页，失败 %d 页，耗时 %.1fs，输出目录：%s"
          % (len(results), len(failures), time.time() - t0, args.out_dir))
    if failures:
        print("失败页：", ", ".join("p%02d" % n for n, _ in failures))
        return 1
    print("下一步：python tools/fidelity_check.py --md \"<卷.md>\" --ocr \"%s\" --th 0.95" % args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
