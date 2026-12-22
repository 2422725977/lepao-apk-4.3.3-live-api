#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""步道乐跑 Android 4.3.3 协议客户端（真机实测于 2026-12-22/23）

4.3.3 的 App 同时使用两套请求协议，走哪个由接口决定：

  A. 新协议 JSON-AES（key= 密文）：Run2/beforeRunV260、report/getOssSts、Login/RefreshToken
       - 参数是 JSON（键按字典序，Android org.json 风格，斜杠转义为 \\/）
       - AES-128-CBC/PKCS5Padding，key/iv 是 App 内存里的两段 16 字符常量（非小程序那组）
       - body: key=<urlencode(base64(密文))>
       - sign = md5( SALT + "".join(k+v for k in sorted(params) if k not in ("mobileDeviceId","sign")) )
         SALT 是 App 内存里一段 16 字符常量；mobileDeviceId 在 JSON 里但**不参与签名**；lpm7 可选
       - 响应 data 仍是小程序那组 AES_KEY/AES_IV 的 base64(AES-128-CBC/PKCS7)

  B. 旧协议 明文 form（wx 风格）：User/User、Run/getTimestampV278、WpIndex/getOssSts、Run/setRunZone …
       - 参数是明文 form（ostype=1、version=233、version_name=4.3.3）
       - sign = md5(sorted(k+v) 拼接 + SIGN_KEY)（与小程序同一把）
       - 响应 data 同上

用法：
  export LEPAO_UID=... LEPAO_TOKEN=...                     # 或 ~/.lepao/token.json
  export LEPAO_JSON_AES_KEY=... LEPAO_JSON_AES_IV=... LEPAO_JSON_SALT=...
  export LEPAO_AES_KEY=... LEPAO_AES_IV=... LEPAO_SIGN_KEY=...   # 响应解密 + 旧协议签名
  python3 apk_client.py json Run2/beforeRunV260
  python3 apk_client.py form User/User
  python3 apk_client.py form Run/recordDetailV270 '{"record_id":"123"}'
  python3 apk_client.py --local json report/getOssSts
  python3 apk_client.py --local --refresh [ACCOUNT]          # 用 refresh_token 续期并写回账号文件
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import http.client
import json
import os
import random
import subprocess
import sys
import time
import urllib.parse

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

# ── 密钥：环境变量优先；发布版占位符已脱敏 ──
AES_KEY = os.environ.get("LEPAO_AES_KEY", "Wet2C8d34f62ndi3").encode()
AES_IV = os.environ.get("LEPAO_AES_IV", "K6iv85jBD8jgf32D").encode()
SIGN_KEY = os.environ.get("LEPAO_SIGN_KEY", "rDJiNB9j7vD2")
JSON_AES_KEY = os.environ.get("LEPAO_JSON_AES_KEY", "goMEzJ1pDpncNHb9").encode()
JSON_AES_IV = os.environ.get("LEPAO_JSON_AES_IV", "ZUrAS2lUidjyY2gK").encode()
JSON_SALT = os.environ.get("LEPAO_JSON_SALT", "eFoqdHOdDy6ViJ0i")

HOST = "api2.lptiyu.com"
UA = "Dalvik/2.1.0 (Linux; U; Android 12; LM-G820N Build/SKQ1.211103.001)"
DEFAULT_DEVICE = "ffffffff-b4be-5c57-ffff-ffffef05ac4a"
DEFAULT_MODEL = "LM-G820N"


def decrypt_data(b64: str) -> str:
    """响应 data：base64(AES-128-CBC/PKCS7) → utf-8 明文。"""
    raw = base64.b64decode(b64)
    return unpad(AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(raw), 16).decode()


def random6() -> str:
    return str(random.randint(100000, 999999))


def load_identity() -> tuple[str, str, str]:
    uid = os.environ.get("LEPAO_UID")
    token = os.environ.get("LEPAO_TOKEN")
    device = os.environ.get("LEPAO_DEVICE", DEFAULT_DEVICE)
    if not (uid and token):
        acct = os.environ.get("LEPAO_ACCOUNT")
        p = os.path.expanduser(f"~/.lepao/accounts/{acct}.json" if acct else "~/.lepao/token.json")
        if os.path.exists(p):
            d = json.load(open(p))
            uid = uid or str(d.get("uid", ""))
            token = token or d.get("token", "")
            device = d.get("mobileDeviceId", device)
    if not (uid and token):
        raise SystemExit("缺少 LEPAO_UID / LEPAO_TOKEN（或 ~/.lepao/token.json）")
    return uid, token, device


def _base_params(extra, uid, token, device, school_id) -> dict:
    u, t = uid, token
    if uid is None or token is None:
        u, t, d = load_identity()
        uid, token = uid or u, token or t
        if device in (None, DEFAULT_DEVICE):
            device = d          # token.json 里记录的登录设备（会话与设备绑定）
    p = {
        "version": "233", "version_name": "4.3.3",
        "mobileModel": DEFAULT_MODEL, "mobileDeviceId": device, "mobileOsVersion": "12",
        "ostype": "1", "school_id": school_id, "uid": u, "token": t,
        "timestamp": str(int(time.time())), "nonce": random6(),
    }
    if extra:
        p.update({k: str(v) for k, v in extra.items()})
    return p


# ── 协议 A：新协议 JSON-AES（key= 密文）────────────────────────────
def build_key_body(extra: dict | None = None, uid: str | None = None, token: str | None = None,
                   device: str = DEFAULT_DEVICE, school_id: str = "0", lpm7: str | None = None) -> str:
    p = _base_params(extra, uid, token, device, school_id)
    if lpm7:
        p["lpm7"] = lpm7
    concat = "".join(f"{k}{p[k]}" for k in sorted(p) if k not in ("mobileDeviceId", "sign"))
    p["sign"] = hashlib.md5((JSON_SALT + concat).encode()).hexdigest()
    js = json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ct = AES.new(JSON_AES_KEY, AES.MODE_CBC, JSON_AES_IV).encrypt(pad(js, 16))
    return "key=" + urllib.parse.quote(base64.b64encode(ct).decode(), safe="")


# ── 协议 B：旧协议 明文 form + md5(concat+SIGN_KEY) ────────────────
def build_form(extra: dict | None = None, uid: str | None = None, token: str | None = None,
               device: str = DEFAULT_DEVICE, school_id: str = "0") -> str:
    p = _base_params(extra, uid, token, device, school_id)
    concat = "".join(f"{k}{p[k]}" for k in sorted(p))
    p["sign"] = hashlib.md5((concat + SIGN_KEY).encode()).hexdigest()
    return urllib.parse.urlencode(p)


def parse_response(text: str) -> dict:
    """JSON → 解 data；返回 {'status','info','is_encrypt','data'(明文 dict/list)}"""
    j = json.loads(text)
    out = {"status": j.get("status"), "info": j.get("info"), "is_encrypt": j.get("is_encrypt")}
    d = j.get("data")
    if isinstance(d, str) and d:
        try:
            out["data"] = json.loads(decrypt_data(d))
        except Exception:
            out["data_raw"] = decrypt_data(d)
    else:
        out["data"] = d
    return out


def _norm(path: str) -> str:
    return path if path.startswith("/v3/api.php/") else "/v3/api.php/" + path.lstrip("/")


def _parse_http(status: int, raw: bytes) -> dict:
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    text = raw.decode("utf-8", "replace")
    try:
        return parse_response(text)
    except Exception:
        return {"status": None, "http": status, "info": "non-json response", "data": text[:300]}


# ── 方式一：手机 curl（出口 IP 与 App 相同）──────────────────────────
def phone_call(path: str, extra: dict | None = None, proto: str = "form", **kw) -> dict:
    """通过 adb shell + 手机自带 curl 发请求。

    path 形如 'User/User'，proto='form' 走旧协议，proto='json' 走 key= 新协议。
    """
    body = build_key_body(extra, **kw) if proto == "json" else build_form(extra, **kw)
    cmd = (
        "curl -s -m 25 -X POST 'https://%s%s' "
        "-H 'Content-Type: application/x-www-form-urlencoded;charset=UTF-8' "
        "-H 'User-Agent: %s' -H 'Accept-Encoding: gzip' --compressed --data-raw '%s'"
        % (HOST, _norm(path), UA, body)
    )
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cmd.sh")
    open(tmp, "w").write(cmd)
    subprocess.run(["adb", "push", tmp, "/sdcard/lp_cmd.sh"], capture_output=True, check=False)
    r = subprocess.run(["adb", "shell", "sh /sdcard/lp_cmd.sh"], capture_output=True, timeout=40)
    text = r.stdout.decode("utf-8", "replace").strip()
    try:
        return parse_response(text)
    except Exception:
        return {"status": None, "info": "non-json response", "data": text[:300]}


# ── 方式二：本机直连 ────────────────────────────────────────────────
def local_call(path: str, extra: dict | None = None, proto: str = "form", host: str = HOST, **kw) -> dict:
    body = (build_key_body(extra, **kw) if proto == "json" else build_form(extra, **kw)).encode()
    conn = http.client.HTTPSConnection(host, 443, timeout=20)
    # 注意：不要手动再写 Host 头（http.client 会自动加，重复 Host → 400）
    conn.putrequest("POST", _norm(path), skip_accept_encoding=True)
    conn.putheader("Connection", "close")
    conn.putheader("Content-Type", "application/x-www-form-urlencoded;charset=UTF-8")
    conn.putheader("Content-Length", str(len(body)))
    conn.putheader("User-Agent", UA)
    conn.putheader("Accept-Encoding", "gzip")
    conn.endheaders(body)
    r = conn.getresponse()
    raw = r.read()
    return _parse_http(r.status, raw)


# ── 登录态续期：Login/RefreshToken（JSON 协议）──────────────────────
def refresh(local: bool = True, account: str | None = None) -> dict:
    """用 refresh_token 换新的 access_token / refresh_token，并写回账号文件。"""
    acct = account or os.environ.get("LEPAO_ACCOUNT")
    p = os.path.expanduser(f"~/.lepao/accounts/{acct}.json" if acct else "~/.lepao/token.json")
    d = json.load(open(p))
    access, refresh_tok = d.get("token", ""), d.get("refresh", "")
    uid, device = str(d.get("uid", "")), d.get("mobileDeviceId", DEFAULT_DEVICE)
    if not (access and refresh_tok):
        raise SystemExit(f"{p} 缺少 token/refresh")
    extra = {"access_token": access, "refresh_token": refresh_tok, "token": access}
    fn = local_call if local else phone_call
    res = fn("Login/RefreshToken", extra, proto="json", uid=uid, token=access, device=device)
    if res.get("status") == 1 and isinstance(res.get("data"), dict):
        nd = res["data"]
        d.update({
            "token": nd.get("access_token", d.get("token")),
            "refresh": nd.get("refresh_token", d.get("refresh")),
            "refresh_expire": nd.get("refresh_expire", d.get("refresh_expire")),
            "uid": str(nd.get("uid", d.get("uid"))),
            "refreshed_at": int(time.time()),
        })
        json.dump(d, open(p, "w"), ensure_ascii=False, indent=1)
        res["saved_to"] = p
    return res


if __name__ == "__main__":
    args = sys.argv[1:]
    local = False
    if args and args[0] == "--local":
        local, args = True, args[1:]
    if args and args[0] == "--refresh":
        acct = args[1] if len(args) > 1 else None
        print(json.dumps(refresh(local=local, account=acct), ensure_ascii=False, indent=1))
        raise SystemExit(0)
    if len(args) < 2:
        print(__doc__)
        raise SystemExit(1)
    proto, path = args[0], args[1]
    extra = json.loads(args[2]) if len(args) > 2 else None
    fn = local_call if local else phone_call
    res = fn(path, extra, proto=proto)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:4000])
