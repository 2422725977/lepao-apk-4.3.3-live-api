#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多账号（代跑客户）登录态管理：列出 / 检查 / 续期。

账号文件：~/.lepao/accounts/<name>.json（auto_ticket.py --account <name> 生成）
         ~/.lepao/token.json（默认账号）

用法：
  python3 accounts.py list                 # 列出所有账号：uid、昵称、token、refresh 到期
  python3 accounts.py check [NAME ...]     # 用各账号调 User/User，看登录态是否还有效
  python3 accounts.py refresh [NAME ...]   # 调 Login/RefreshToken 续期（不写 NAME 则全部续期）
"""
import glob
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apk_client  # noqa: E402

ACCT_DIR = os.path.expanduser("~/.lepao/accounts")


def account_files():
    out = {}
    for p in sorted(glob.glob(os.path.join(ACCT_DIR, "*.json"))):
        out[os.path.splitext(os.path.basename(p))[0]] = p
    d = os.path.expanduser("~/.lepao/token.json")
    if os.path.exists(d):
        out.setdefault("(default)", d)
    return out


def fmt_left(ts):
    try:
        left = int(ts) - int(time.time())
    except Exception:
        return "?"
    if left <= 0:
        return "已过期"
    return f"{left // 86400}天{left % 86400 // 3600}小时后"


def cmd_list():
    fs = account_files()
    if not fs:
        print("没有账号文件")
        return
    for name, p in fs.items():
        d = json.load(open(p))
        tok = d.get("token", "")
        print(f"{name:12s} uid={d.get('uid',''):>10s} name={d.get('name','')!r:10s} "
              f"token={tok[:6]}…{tok[-4:]}  refresh到期: {fmt_left(d.get('refresh_expire'))}  "
              f"续期于: {time.strftime('%m-%d %H:%M', time.localtime(d['refreshed_at'])) if d.get('refreshed_at') else '-'}")


def _select(args):
    fs = account_files()
    if not args:
        return fs
    return {a: fs[a] for a in args if a in fs}


def cmd_check(args):
    for name, p in _select(args).items():
        d = json.load(open(p))
        res = apk_client.local_call("User/User", uid=str(d.get("uid")), token=d.get("token"),
                                    device=d.get("mobileDeviceId", apk_client.DEFAULT_DEVICE))
        if res.get("status") == 1 and isinstance(res.get("data"), dict):
            dd = res["data"]
            print(f"{name:12s} ✅ status=1 name={dd.get('name','')!r} uid={dd.get('uid','')} points={dd.get('points','')}")
        else:
            print(f"{name:12s} ❌ status={res.get('status')} info={res.get('info')}")


def cmd_refresh(args):
    for name in _select(args):
        try:
            res = apk_client.refresh(local=True, account=None if name == "(default)" else name)
            if res.get("status") == 1:
                dd = res.get("data", {})
                print(f"{name:12s} ✅ 续期成功 access={str(dd.get('access_token'))[:6]}… refresh到期: {fmt_left(dd.get('refresh_expire'))}")
            else:
                print(f"{name:12s} ❌ status={res.get('status')} info={res.get('info')}")
        except Exception as e:  # noqa: BLE001
            print(f"{name:12s} ❌ {type(e).__name__}: {e}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    rest = sys.argv[2:]
    if cmd == "list":
        cmd_list()
    elif cmd == "check":
        cmd_check(rest)
    elif cmd == "refresh":
        cmd_refresh(rest)
    else:
        print(__doc__)
