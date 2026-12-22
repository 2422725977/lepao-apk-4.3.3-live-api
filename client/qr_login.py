#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""步道乐跑 电脑后台（lerun.lptiyu.com）扫码登录客户端

流程（来自 /setting.php/index/login.html 页面 JS）:
  1. GET  login.html                -> 拿会话 cookie（admin/acw_tc）
  2. POST createCode                -> {"code":1,"data":"<32位hex code>"}  二维码内容就是这串 code
  3. 用手机 App「登录电脑后台」页右上角的扫一扫扫这张码（App 实际调用的是
     POST /v3/api.php/SchoolAdmin/loginAdmin，旧协议明文 form，额外字段 ticket=<code>；
     也可以用 --confirm 让本机 apk_client 直接替你发这一步，不必用手机）
  4. POST checkCode {code, schoolID} 轮询:
       code=4 等待扫码 / code=1 登录成功(Set-Cookie 即后台会话) / code=2 码过期(重新起票)
       code=3 多所学校管理员 -> 选学校后带 schoolID 重新轮询 / code=5 提示并刷新 / code=0 一般错误
       （实测普通学生账号: loginAdmin 返回 status=1，但 checkCode 返回 {"code":0,"msg":"你不是管理员"}）

用法:
  python3 qr_login.py --out qr.png --poll          # 起票+显示二维码+轮询到登录成功
  python3 qr_login.py --poll --school-id 123       # 多学校时指定学校
  python3 qr_login.py --poll --confirm             # 本机 apk_client 直接调 SchoolAdmin/loginAdmin 绑定票
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

BASE = "https://lerun.lptiyu.com"
LOGIN = BASE + "/setting.php/index/login.html"
CREATE = BASE + "/setting.php/index/createCode"
CHECK = BASE + "/setting.php/index/checkCode"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
SESSION_OUT = Path.home() / ".lepao" / "admin_session.json"


def new_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "X-Requested-With": "XMLHttpRequest",
        "Referer": LOGIN,
    })
    s.get(LOGIN, timeout=20)  # 拿初始 cookie
    return s


def create_code(s: requests.Session) -> str:
    r = s.post(CREATE, timeout=20)
    j = r.json()
    if j.get("code") != 1 or not j.get("data"):
        raise RuntimeError(f"createCode 失败: {j}")
    return j["data"]


def check_code(s: requests.Session, code: str, school_id: int = 0) -> dict:
    r = s.post(CHECK, data={"code": code, "schoolID": school_id}, timeout=20)
    return r.json()


def confirm_admin(code: str, device: str | None = None) -> dict:
    """等价于「手机 App 扫码」：用当前登录账号的 uid/token 调 SchoolAdmin/loginAdmin 绑定这张票。

    实测要点（2026-12-23）:
      - 旧协议明文 form + sign=md5(concat+SIGN_KEY)，额外字段 ticket=<code>；
      - mobileDeviceId 必须与该 token 签发时的设备一致，否则 101「登录信息失效」；
        用默认设备 ffffffff-b4be-5c57-ffff-ffffef05ac4a 调本机返回 {"status":1,"data":null}。
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import apk_client  # noqa: E402
    kw = {"proto": "form"}
    if device:
        kw["device"] = device
    return apk_client.local_call("SchoolAdmin/loginAdmin", {"ticket": code}, **kw)


def render_qr(text: str, out: str | None = None) -> None:
    try:
        import qrcode
    except ImportError:
        print("(未装 qrcode 库，二维码内容原样给出)", text)
        return
    qr = qrcode.QRCode(border=2)
    qr.add_data(text)
    qr.make()
    qr.print_ascii(invert=True)
    if out:
        img = qr.make_image()
        img.save(out)
        print(f"二维码已保存: {out}")


def save_session(s: requests.Session, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "cookies": s.cookies.get_dict(),
    }
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("后台会话 cookie 已保存:", out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="qr.png", help="二维码 PNG 输出路径")
    ap.add_argument("--poll", action="store_true", help="轮询 checkCode 直到登录成功/超时")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--school-id", type=int, default=0, help="多学校管理员时指定学校 id")
    ap.add_argument("--session-out", default=str(SESSION_OUT))
    ap.add_argument("--confirm", action="store_true",
                    help="不用手机扫：本机 apk_client 直接调 SchoolAdmin/loginAdmin 绑定票（需 ~/.lepao/token.json 或 LEPAO_UID/LEPAO_TOKEN）")
    ap.add_argument("--device", default=None, help="--confirm 时使用的 mobileDeviceId（默认同 apk_client）")
    a = ap.parse_args()

    s = new_session()
    code = create_code(s)
    print("二维码内容(code):", code)
    render_qr(code, a.out)
    if a.confirm:
        r = confirm_admin(code, a.device)
        print("loginAdmin(确认) ->", json.dumps(r, ensure_ascii=False)[:200])
    if not a.poll:
        return 0

    school_id = a.school_id
    deadline = time.time() + a.timeout
    while time.time() < deadline:
        j = check_code(s, code, school_id)
        c = j.get("code")
        if c == 4:
            time.sleep(a.interval)
            continue
        if c == 1:
            print("扫码登录成功:", j.get("msg"))
            print("cookies:", s.cookies.get_dict())
            save_session(s, Path(a.session_out))
            return 0
        if c == 2:
            print("二维码过期，重新起票")
            code = create_code(s)
            print("新 code:", code)
            render_qr(code, a.out)
            continue
        if c == 3:
            schools = j.get("data") or []
            print("检测到多个学校管理员身份，请选择学校:")
            for it in schools:
                print(f"  id={it.get('id')}  {it.get('name')}")
            if school_id:
                continue
            return 3
        if c == 5:
            print("提示:", j.get("msg"), "-> 刷新二维码")
            code = create_code(s)
            render_qr(code, a.out)
            continue
        print("登录失败:", j)
        return 0 if c == 0 else 1
    print("超时")
    return 1


if __name__ == "__main__":
    sys.exit(main())
