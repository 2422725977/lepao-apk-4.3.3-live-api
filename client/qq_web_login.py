#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 QQ 网页 OAuth 拿到的 access_token + openid 直接换乐跑 token（不需要手机、不需要票据）。

链条：
  1) 任意浏览器打开  https://graph.qq.com/oauth2.0/m_authorize?response_type=token
     &client_id=1105660458&display=mobile&scope=get_user_info&redirect_uri=auth%3A%2F%2Ftauth.qq.com%2F
  2) QQ号+密码(或扫码)登录并同意授权 → 页面跳到 auth://tauth.qq.com/#access_token=..&openid=..（fragment）
  3) 本脚本：POST Login/quickLoginV339（type=2 QQ 分支）→ 拿到该账号的 uid/token
  4) 落盘 ~/.lepao/accounts/<name>.json，之后 accounts.py / 代跑脚本直接用这个账号

用法：
  python3 qq_web_login.py --access-token <AT> --openid <OPENID> --account 客户A --nick 张三
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apk_client as C  # noqa: E402

# 真机捕获的 lpm7（80 字节设备指纹的 base64，110 字符含换行）。未验证是否必填，缺省沿用捕获值最稳。
LPM7_DEFAULT = (
    "wbC1n0tXx8ORyrM6LBEyYzcdQFhWo3sX4HKLt5nLzBBuXJUFWhvR6YRHteZxQz7wXLW6PiW/H2/jhqILSdkC//4556v\nQKbAl7TayzRqFTd2KxKXj9vlQz5+OxA="
)
ACCT_DIR = os.path.expanduser("~/.lepao/accounts")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--access-token", required=True)
    ap.add_argument("--openid", default="")
    ap.add_argument("--account", default="qqweb")
    ap.add_argument("--nick", default="")
    ap.add_argument("--avatar", default="http://thirdqq.qlogo.cn/ek_qqapp/QQ_APPID/100")
    ap.add_argument("--lpm7", default=LPM7_DEFAULT)
    ap.add_argument("--no-lpm7", action="store_true")
    ap.add_argument("--raw", action="store_true", help="打印原始响应")
    args = ap.parse_args()

    openid = args.openid.strip()
    if not openid:
        me = C.local_call("graph/me", {"access_token": args.access_token}) if False else None
        print(json.dumps({"status": 0, "info": "没给 openid，可先浏览器访问 https://graph.qq.com/oauth2.0/me?access_token=AT 取 openid"}, ensure_ascii=False))
        raise SystemExit(2)

    extra = {
        "accesstoken": args.access_token.strip() + "\n",
        "openid": openid + "\n",
        "type": "2",
        "nick_name": args.nick or "QQ用户",
        "avatar_url": args.avatar,
    }
    if not args.no_lpm7 and args.lpm7:
        extra["lpm7"] = args.lpm7

    r = C.local_call("Login/quickLoginV339", extra, proto="form")
    if args.raw:
        print(json.dumps(r, ensure_ascii=False)[:2000])
    data = r.get("data") if isinstance(r.get("data"), dict) else None
    if r.get("status") != 1 or not data or not data.get("token"):
        print(json.dumps({"status": r.get("status"), "info": r.get("info"), "data": data}, ensure_ascii=False, indent=2))
        raise SystemExit(1)

    import re
    args.account = re.sub(r"[^0-9A-Za-z_\u4e00-\u9fa5-]", "_", args.account)[:40] or "qqweb"
    os.makedirs(ACCT_DIR, exist_ok=True)
    rec = {
        "name": args.account, "uid": data.get("uid"), "token": data.get("token"),
        "openid": data.get("openid") or openid, "nick": data.get("name") or args.nick,
        "phone": data.get("phone", ""), "school_id": data.get("school_id", "0"),
        "mobileDeviceId": C.DEFAULT_DEVICE, "saved_at": int(time.time()),
        "source": "qq-web-oauth",
    }
    path = os.path.join(ACCT_DIR, args.account + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": True, "account": args.account, "uid": rec["uid"], "token": rec["token"][:8] + "…",
                      "file": path}, ensure_ascii=False))


if __name__ == "__main__":
    main()
