#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""步道乐跑 跨机登录：QQ / 微信 授权凭证 → 票据(二维码/链接) → 任意机器换取乐跑 token

背景（真机实测 2026-12-23）：
  App 的「QQ登录」走 Login/quickLoginV339，请求体是 JSON-AES（key= 密文），明文含
  accesstoken / openid / nonce / lpm7 / avatar_url / nick_name / type 等；服务端拿
  accesstoken+openid 去 QQ 开放平台核验，核验通过就签发乐跑 access_token+refresh_token。
  这个接口不绑设备、不绑 IP —— 只要参数齐全且签名正确，任何机器都能换到 token。

票据(ticket) = 把一次真机登录里除 timestamp/sign 外的全部字段压缩后的 base64url：
  QQ   : type="2"（实测可用）
  微信 : type="3"（服务端存在该分支，返回「openid或accesstoken参数无效」；
         需要真机微信登录成功时捕获的 accesstoken+openid+nonce+lpm7 才能换到 token）

实测约束：
  * nonce 必须沿用捕获值（随机新 nonce → 服务端回「登录openid不能为空!」）
  * timestamp 用本机当前秒级时间、重新签名即可（同一 nonce 可重复使用）
  * sign = md5(JSON_SALT + "".join(k+v for k in sorted(params) if k not in EXCLUDED))
  * 同 nonce 连续调用会触发限频「请稍后重试!」
  * 换到的新 token 会顶掉旧会话（手机端可能被踢下线）

用法：
  # 1) 直接从真机捕获的明文 JSON 生成票据（去掉 sign/timestamp 后压缩）
  python3 quick_login_qr.py --from-capture /tmp/lpx4/ql_pt2.json --make-ticket ticket.txt

  # 2) 本机直接换 token（不经二维码）
  python3 quick_login_qr.py --ticket-file ticket.txt --direct

  # 3) 起一个本地 HTTP 服务，把链接/二维码给手机相机或微信/QQ 扫 → 页面打开即完成登录
  python3 quick_login_qr.py --ticket-file ticket.txt --serve --port 8765 --qr qr.png

  # 4) 只要二维码图片/链接
  python3 quick_login_qr.py --ticket-file ticket.txt --qr qr.png --print-link
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import http.server
import json
import os
import random
import socket
import socketserver
import sys
import time
import urllib.parse
import zlib
from pathlib import Path

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

# ── 密钥：环境变量优先；发布版占位符已脱敏 ──
AES_KEY = os.environ.get("LEPAO_AES_KEY", "Wet2C8d34f62ndi3").encode()          # 响应 data 解密 key
AES_IV = os.environ.get("LEPAO_AES_IV", "K6iv85jBD8jgf32D").encode()            # 响应 data 解密 iv
JSON_AES_KEY = os.environ.get("LEPAO_JSON_AES_KEY", "goMEzJ1pDpncNHb9").encode()  # 请求 JSON 加密 key
JSON_AES_IV = os.environ.get("LEPAO_JSON_AES_IV", "ZUrAS2lUidjyY2gK").encode()    # 请求 JSON 加密 iv
JSON_SALT = os.environ.get("LEPAO_JSON_SALT", "eFoqdHOdDy6ViJ0i")                  # 签名盐

HOST = os.environ.get("LEPAO_HOST", "api2.lptiyu.com")
PATH = "/v3/api.php/Login/quickLoginV339"
UA = "Dalvik/2.1.0 (Linux; U; Android 12; LM-G820N Build/SKQ1.211103.001)"
TOKEN_OUT = Path.home() / ".lepao" / "token.json"


def token_path(account: str | None = None) -> Path:
    """默认 ~/.lepao/token.json；--account NAME → ~/.lepao/accounts/NAME.json（多账号并存）。"""
    if account:
        return Path.home() / ".lepao" / "accounts" / f"{account}.json"
    return Path.home() / ".lepao" / "token.json"

# 不参与签名的字段（实测：含 mobileDeviceId 会「非法请求」；nick_name/avatar_url 同样排除）
EXCLUDED_FROM_SIGN = {"mobileDeviceId", "sign", "nick_name", "avatar_url"}

# 票据里保留的字段（一次真机登录请求的明文里除 timestamp/sign 外的全部字段）
TICKET_FIELDS = [
    "accesstoken", "avatar_url", "lpm7", "mobileDeviceId", "mobileModel",
    "mobileOsVersion", "nick_name", "nonce", "openid", "ostype", "school_id",
    "token", "type", "uid", "version", "version_name",
]


# ───────────────────────── 协议原语 ─────────────────────────
def sign_of(params: dict) -> str:
    """JSON 协议签名：md5(SALT + 按键字典序拼接的 k+v)，排除 EXCLUDED_FROM_SIGN。"""
    s = "".join(f"{k}{params[k]}" for k in sorted(params) if k not in EXCLUDED_FROM_SIGN)
    return hashlib.md5((JSON_SALT + s).encode("utf-8")).hexdigest()


def encrypt_params(params: dict) -> str:
    """JSON 明文 → AES-128-CBC/PKCS7 → base64 → `key=<urlencode>` 表单体。"""
    pt = json.dumps(params, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ct = AES.new(JSON_AES_KEY, AES.MODE_CBC, JSON_AES_IV).encrypt(pad(pt, 16))
    return "key=" + urllib.parse.quote(base64.b64encode(ct).decode())


def decrypt_data(b64: str) -> str:
    """响应 data：base64(AES-128-CBC/PKCS7) → utf-8 明文（与 wx 协议同一组 key/iv）。"""
    raw = base64.b64decode(b64)
    return unpad(AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(raw), 16).decode("utf-8")


def _new_nonce() -> str:
    return str(random.randint(100000, 999999))


def call_quick_login(params: dict, timeout: int = 25) -> dict:
    """带签名的 quickLoginV339 调用；返回外层 JSON（status/info/data 已解密成 dict）。"""
    p = dict(params)
    p.pop("sign", None)
    p["timestamp"] = str(int(time.time()))
    p["sign"] = sign_of(p)
    body = encrypt_params(p)
    conn = http.client.HTTPSConnection(HOST, 443, timeout=timeout)
    headers = {
        "Host": HOST,
        "Connection": "close",
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": UA,
        "Accept-Encoding": "gzip",
    }
    conn.request("POST", PATH, body=body, headers=headers)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    txt = raw.decode("utf-8", "replace")
    try:
        outer = json.loads(txt)
    except Exception:
        raise RuntimeError(f"HTTP {resp.status}: {txt[:300]}")
    if isinstance(outer.get("data"), str) and outer["data"]:
        try:
            outer["data"] = json.loads(decrypt_data(outer["data"]))
        except Exception:
            pass
    return outer


# ───────────────────────── 票据 ─────────────────────────
def make_ticket(capture: dict) -> str:
    """从一次真机 quickLoginV339 明文 JSON 生成票据（zlib+base64url）。"""
    slim = {k: capture[k] for k in TICKET_FIELDS if k in capture and capture[k] not in (None, "")}
    if "type" not in slim:
        slim["type"] = "2"
    raw = json.dumps(slim, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode().rstrip("=")


def load_ticket(ticket: str) -> dict:
    pad_ = "=" * (-len(ticket) % 4)
    raw = zlib.decompress(base64.urlsafe_b64decode(ticket + pad_))
    return json.loads(raw.decode("utf-8"))


def save_tokens(resp_data: dict, source: str = "quickLoginV339", device: str | None = None) -> dict:
    out = {
        "uid": str(resp_data.get("uid", "")),
        "token": resp_data.get("access_token", ""),
        "refresh": resp_data.get("refresh_token", ""),
        "refresh_expire": resp_data.get("refresh_expire", 0),
        "openid": resp_data.get("openid", ""),
        "name": resp_data.get("name", ""),
        "source": source,
        "saved_at": int(time.time()),
    }
    if device:
        out["mobileDeviceId"] = device
    TOKEN_OUT.parent.mkdir(parents=True, exist_ok=True)
    old = {}
    if TOKEN_OUT.exists():
        try:
            old = json.loads(TOKEN_OUT.read_text())
        except Exception:
            old = {}
    merged = dict(old)
    merged.update(out)
    TOKEN_OUT.write_text(json.dumps(merged, ensure_ascii=False, indent=1))
    return out


# ───────────────────────── 二维码 / 链接 ─────────────────────────
def lan_ip() -> str:
    """取本机真实局域网 IP（跳过 Clash 的 198.18.0.0/15 fake-IP 与 utun 网卡）。"""
    import re
    import subprocess
    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
        ips = re.findall(r"inet (\d+\.\d+\.\d+\.\d+)", out)
        cand = [ip for ip in ips if ip.startswith(("192.168.", "10.", "172.16.", "172.17.", "172.18.", "172.19.",
                                                    "172.2", "172.30.", "172.31.")) and not ip.startswith("198.18.")]
        if cand:
            return cand[0]
    except Exception:
        pass
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def render_qr(link: str, out_png: str | None = None) -> None:
    import qrcode  # pip install qrcode pillow
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=8, border=2)
    q.add_data(link)
    q.make(fit=True)
    if out_png:
        q.make_image(fill_color="black", back_color="white").save(out_png)
    try:
        q.print_ascii(invert=True)
    except Exception:
        pass


def make_handler(ticket: str, state: dict):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # noqa: N802
            sys.stderr.write("[http] " + fmt % args + "\n")

        def _html(self, code: int, body: str):
            data = ("<!doctype html><meta charset=utf-8><title>步道乐跑 扫码登录</title>"
                    "<style>body{font:15px/1.6 -apple-system,'PingFang SC',sans-serif;margin:24px;max-width:760px}"
                    "pre{background:#111;color:#9f9;padding:12px;border-radius:8px;overflow:auto;white-space:pre-wrap;word-break:break-all}"
                    ".ok{color:#0a7}.err{color:#c00}</style>" + body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlparse(self.path)
            if u.path == "/":
                self._html(200, "<h2>步道乐跑 · 扫码登录服务</h2>"
                                "<p>用手机相机 / 微信 / QQ 扫二维码，或直接打开本机生成的链接，即可在本服务所在机器上换取乐跑 token。</p>"
                                f"<p>ticket: <code>{ticket[:24]}…</code>（{len(ticket)} 字符）</p>")
                return
            if u.path.startswith("/t/"):
                tk = u.path[3:]
                try:
                    params = load_ticket(tk)
                except Exception as e:
                    self._html(400, f"<h2 class=err>票据无法解析</h2><pre>{e}</pre>")
                    return
                if params.get("type") == "2":
                    who = "QQ"
                elif params.get("type") == "3":
                    who = "微信"
                else:
                    who = f"type={params.get('type')}"
                try:
                    outer = call_quick_login(params)
                except Exception as e:
                    self._html(502, f"<h2 class=err>调用失败</h2><pre>{e}</pre>")
                    return
                if outer.get("status") != 1 or not isinstance(outer.get("data"), dict):
                    self._html(400, f"<h2 class=err>{who} 登录未成功</h2><p>info: {outer.get('info')}</p>"
                                    f"<pre>{json.dumps(outer, ensure_ascii=False, indent=1)[:2000]}</pre>")
                    return
                d = outer["data"]
                saved = save_tokens(d, device=params.get("mobileDeviceId"))
                state["last"] = saved
                html = ("<h2 class=ok>✅ 登录成功（" + who + "授权）</h2>"
                        f"<p>账号：<b>{d.get('name','')}</b>（uid {d.get('uid','')}）</p>"
                        f"<p>token 已写入本机 <code>{TOKEN_OUT}</code>，可直接用于 apk_client.py / apk433.py。</p>"
                        "<pre>" + json.dumps(d, ensure_ascii=False, indent=1) + "</pre>")
                self._html(200, html)
                return
            self._html(404, "<h2>404</h2>")

    return H


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


# ───────────────────────── CLI ─────────────────────────
def main() -> None:
    global TOKEN_OUT
    ap = argparse.ArgumentParser(description="步道乐跑 QQ/微信 授权凭证 → 二维码/链接 → 跨机换取 token")
    ap.add_argument("--from-capture", help="真机捕获的 quickLoginV339 明文 JSON（含 sign 也可）")
    ap.add_argument("--ticket-file", help="已有 ticket 文本文件")
    ap.add_argument("--ticket", help="直接给 ticket 字符串")
    ap.add_argument("--make-ticket", help="把 --from-capture 生成的 ticket 写入该文件")
    ap.add_argument("--direct", action="store_true", help="本机直接调用接口换 token")
    ap.add_argument("--serve", action="store_true", help="启动本地 HTTP 扫码登录服务")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--public-host", help="二维码/链接里写的主机名（默认自动取局域网 IP）")
    ap.add_argument("--qr", help="把链接二维码保存为 PNG")
    ap.add_argument("--print-link", action="store_true", help="打印链接")
    ap.add_argument("--out", default=None, help="token 输出路径（默认 ~/.lepao/token.json）")
    ap.add_argument("--account", default=None, help="多账号：写入 ~/.lepao/accounts/<NAME>.json")
    args = ap.parse_args()

    TOKEN_OUT = Path(args.out) if args.out else token_path(args.account)

    ticket = args.ticket
    if not ticket and args.from_capture:
        cap = json.loads(Path(args.from_capture).read_text())
        ticket = make_ticket(cap)
        print(f"[ticket] {len(ticket)} chars")
        if args.make_ticket:
            Path(args.make_ticket).write_text(ticket)
            print(f"[ticket] saved → {args.make_ticket}")
    if not ticket and args.ticket_file:
        ticket = Path(args.ticket_file).read_text().strip()
    if not ticket:
        ap.error("需要 --from-capture / --ticket-file / --ticket 之一")
        return

    if args.direct:
        params = load_ticket(ticket)
        for attempt in range(4):
            outer = call_quick_login(params)
            if outer.get("info") == "请稍后重试!" and attempt < 3:
                print(f"[wait] 限频「请稍后重试!」，{15 * (attempt + 1)}s 后重试 …", file=sys.stderr)
                time.sleep(15 * (attempt + 1))
                continue
            break
        print(json.dumps(outer, ensure_ascii=False, indent=1))
        if outer.get("status") == 1 and isinstance(outer.get("data"), dict):
            save_tokens(outer["data"], device=params.get("mobileDeviceId"))
            print(f"[ok] token 已写入 {TOKEN_OUT}")
        else:
            print("[fail] 登录未成功:", outer.get("info"))
        return

    host = args.public_host or lan_ip()
    link = f"http://{host}:{args.port}/t/{ticket}"
    if args.print_link or not args.serve:
        print(link)
    if args.qr or args.serve:
        render_qr(link, args.qr)

    if args.serve:
        state: dict = {}
        srv = _Server((args.host, args.port), make_handler(ticket, state))
        print(f"[serve] http://{args.host}:{args.port}  →  扫码链接: {link[:80]}…")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\n[serve] stopped")


if __name__ == "__main__":
    main()
