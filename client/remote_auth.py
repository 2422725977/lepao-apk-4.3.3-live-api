#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""远程授权：让不在身边的客户在自己设备上完成 QQ 授权，本机自动抓票。

原理（2026-12-23 实测）：
  - quickLoginV339 只需要一对有效的 QQ `accesstoken + openid`；
    `lpm7` 可省略、`nonce` 可任意（间隔 35s 以上调，删 lpm7 / 改 nonce 均 status 1）。
  - 之前的失败全部来自服务端限频（同一账号 ~30s 一次），不是凭证绑定。
  - 所以「客户在自己设备上完成 QQ 授权」这条路成立：只要他的 QQ 在我们的手机上登录过并点了同意，
    我们抓到的票据就是他的账号。

两种远程方式：
  A. 共享手机屏幕（推荐）—— 客户远程看到/操作我们这台手机的 QQ 授权页，自己点「同意」
  B. 短信验证码代登 —— 我们操作手机，客户读自己手机上的 QQ 验证码报给我们

用法：
  python3 remote_auth.py --account client1 --wait 120              # 起 scrcpy + 走授权，等 120s 给客户操作
  python3 remote_auth.py --account client1 --wait 120 --tailscale  # 额外打印 Tailscale IP 供异地连接
  python3 remote_auth.py --account client1 --wait 120 --no-scrcpy  # 只走授权（客户用别的远控软件）
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FLOWS = "/tmp/lpx4/mitm6.flows"


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    # 排除 Clash 等虚拟网卡
    for bad in ("198.18.", "198.19.", "172.17.", "127."):
        if ip.startswith(bad):
            out = subprocess.run(["ifconfig"], capture_output=True, text=True).stdout
            for line in out.splitlines():
                line = line.strip()
                if line.startswith("inet ") and not any(b in line for b in ("198.18.", "198.19.", "127.")):
                    cand = line.split()[1]
                    if cand.count(".") == 3:
                        return cand
            break
    return ip


def tailscale_ip() -> str | None:
    exe = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    try:
        out = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=5)
        ip = out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
        return ip or None
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", required=True, help="账号名（token→~/.lepao/accounts/<name>.json）")
    ap.add_argument("--wait", type=int, default=120, help="停在 QQ 授权页等客户操作的秒数")
    ap.add_argument("--flows", default=DEFAULT_FLOWS, help="mitmdump 的 .flows 文件")
    ap.add_argument("--no-scrcpy", action="store_true", help="不启动 scrcpy")
    ap.add_argument("--scrcpy-args", default="--max-size=1024 --max-fps=15 --stay-awake",
                    help="额外传给 scrcpy 的参数")
    ap.add_argument("--tailscale", action="store_true", help="打印 Tailscale IP（异地连接用）")
    ap.add_argument("--dry", action="store_true", help="只走到点 QQ登录 之前，测试 UI")
    a = ap.parse_args()

    if not a.no_scrcpy and shutil.which("scrcpy"):
        args = ["scrcpy", *a.scrcpy_args.split()]
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"[remote] scrcpy 已启动（客户可用任何远程桌面/远控软件看这块窗口）")

    ip = lan_ip()
    print(f"[remote] 手机屏幕串流地址（同网段设备）：<本机IP>:{'scrcpy 默认 5555 无线 / USB 直连'}")
    print(f"[remote] 本机 LAN IP: {ip}")
    if a.tailscale:
        ts = tailscale_ip()
        print(f"[remote] Tailscale IP: {ts or '未安装/未登录 tailscale'}")

    print("\n[remote] 接下来：")
    print(f"  1) 手机切到 QQ 登录（若客户 QQ 不在本机，先在 QQ App 里「切换账号/密码登录/短信验证码登录」登录客户 QQ）")
    print(f"  2) 脚本停在 QQ 授权页 {a.wait}s，客户在自己设备上看到这一幕并点「同意」")
    print(f"  3) 自动抓 quickLoginV339 → 出票 → 换 token → 写 ~/.lepao/accounts/{a.account}.json")
    print("  4) 完成后验证：python3 accounts.py check " + a.account)

    cmd = [sys.executable, os.path.join(HERE, "auto_ticket.py"),
           "--adb-relogin", "--wait-approve", str(a.wait),
           "--flows", a.flows, "--account", a.account, "--direct"]
    if a.dry:
        cmd.append("--dry")
    print("\n[remote] 执行:", " ".join(cmd[1:]))
    t0 = time.time()
    rc = subprocess.call(cmd)
    print(f"[remote] 结束，用时 {time.time()-t0:.0f}s，退出码 {rc}")
    if rc == 0:
        subprocess.call([sys.executable, os.path.join(HERE, "accounts.py"), "check", a.account])
    return rc


if __name__ == "__main__":
    raise SystemExit(main())