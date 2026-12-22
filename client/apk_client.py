#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""步道乐跑 Android 4.3.3 真机协议客户端（实测于 2026-12-22）

和「小程序协议」的区别（实测）：
  * 请求体是**明文** form（ostype=1、version=233、version_name=4.3.3），
    不是 data=<AES密文>；签名 sign 算法相同：md5(sorted(k+v) 拼接 + SIGN_KEY)
  * 响应体 data 仍是 base64(AES-128-CBC/PKCS7)，用同一组 AES_KEY/AES_IV 解开
  * 少数接口（Login/RefreshToken、Run2/beforeRunV260、report/getOssSts）的请求体是
    `key=<base64密文>`，密文算法未解出 → 本客户端无法伪造这三个请求，只能读取抓包响应

出口约束（实测）：
  * 同一 token 从非手机出口直连 → status 101/102（账号已在其他手机登录/登录信息失效）
  * 手机 curl（adb shell，同出口 IP）→ status 1，data 正常解密
  * 同一 (timestamp, nonce, sign) 重放 → status 0 非法请求2，必须每次重新签

用法：
  export LEPAO_UID=... LEPAO_TOKEN=...          # 或 ~/.lepao/token.json
  python3 apk_client.py User/User
  python3 apk_client.py Message/unreadMessageNumV220
  python3 apk_client.py --local User/User       # 本机直连（多半 101/102）
"""
from __future__ import annotations

import base64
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
from Crypto.Util.Padding import unpad

# ── 密钥：环境变量优先，缺省用占位符（发布版已脱敏）──
AES_KEY = os.environ.get("LEPAO_AES_KEY", "Wet2C8d34f62ndi3").encode()
AES_IV = os.environ.get("LEPAO_AES_IV", "K6iv85jBD8jgf32D").encode()
SIGN_KEY = os.environ.get("LEPAO_SIGN_KEY", "rDJiNB9j7vD2")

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
        p = os.path.expanduser("~/.lepao/token.json")
        if os.path.exists(p):
            d = json.load(open(p))
            uid = uid or str(d.get("uid", ""))
            token = token or d.get("token", "")
            device = d.get("mobileDeviceId", device)
    if not (uid and token):
        raise SystemExit("缺少 LEPAO_UID / LEPAO_TOKEN（或 ~/.lepao/token.json）")
    return uid, token, device


def build_form(extra: dict | None = None, uid: str | None = None, token: str | None = None,
               device: str = DEFAULT_DEVICE, school_id: str = "0") -> str:
    """按真机顺序构造明文 form + sign。"""
    u, t, _ = load_identity() if (uid is None or token is None) else (uid, token, device)
    p = {
        "version": "233", "version_name": "4.3.3",
        "mobileModel": DEFAULT_MODEL, "mobileDeviceId": device, "mobileOsVersion": "12",
        "ostype": "1", "school_id": school_id, "uid": u, "token": t,
        "timestamp": str(int(time.time())), "nonce": random6(),
    }
    if extra:
        p.update({k: str(v) for k, v in extra.items()})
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


# ── 方式一：手机 curl（同出口，可用）────────────────────────────────
def phone_call(path: str, extra: dict | None = None, **kw) -> dict:
    """通过 adb shell + 手机自带 curl 发请求，出口 IP 与 App 相同。

    path 形如 'User/User'（不含 /v3/api.php/），也接受完整 '/v3/api.php/...'
    """
    if not path.startswith("/v3/api.php/"):
        path = "/v3/api.php/" + path.lstrip("/")
    body = build_form(extra, **kw)
    cmd = (
        "curl -s -m 25 -X POST 'https://%s%s' "
        "-H 'Content-Type: application/x-www-form-urlencoded;charset=UTF-8' "
        "-H 'User-Agent: %s' -H 'Accept-Encoding: gzip' --data-raw '%s'"
        % (HOST, path, UA, body)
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


# ── 方式二：本机直连（仅当出口 IP 与登录时一致才有用）───────────────
def local_call(path: str, extra: dict | None = None, host: str = HOST, **kw) -> dict:
    if not path.startswith("/v3/api.php/"):
        path = "/v3/api.php/" + path.lstrip("/")
    body = build_form(extra, **kw).encode()
    conn = http.client.HTTPSConnection(host, 443, timeout=15)
    # 注意：不要手动再写 Host 头（http.client 会自动加，重复 Host → 400）
    conn.putrequest("POST", path, skip_accept_encoding=True)
    conn.putheader("Connection", "close")
    conn.putheader("Content-Type", "application/x-www-form-urlencoded;charset=UTF-8")
    conn.putheader("Content-Length", str(len(body)))
    conn.putheader("User-Agent", UA)
    conn.putheader("Accept-Encoding", "gzip")
    conn.endheaders(body)
    r = conn.getresponse()
    raw = r.read()
    if r.getheader("content-encoding") == "gzip":
        import gzip
        raw = gzip.decompress(raw)
    text = raw.decode("utf-8", "replace")
    try:
        return parse_response(text)
    except Exception:
        return {"status": r.status, "info": "non-json response", "data": text[:300]}


if __name__ == "__main__":
    args = sys.argv[1:]
    local = False
    if args and args[0] == "--local":
        local, args = True, args[1:]
    if not args:
        print(__doc__)
        raise SystemExit(1)
    fn = local_call if local else phone_call
    res = fn(args[0])
    print(json.dumps(res, ensure_ascii=False, indent=1)[:4000])
