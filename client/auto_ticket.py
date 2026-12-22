#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令重新出票：手机 App 退出登录 → QQ 授权 → 从 mitmproxy 抓包文件里取最新一次
quickLoginV339 → 解密明文 → 生成新票据 → 出二维码/链接/直接换 token。

一个票据只对应一个账号（票据里就是该账号的 QQ accesstoken + openid）。要换别的账号：
  1) 先在手机 QQ 里登录那个账号（或先 `--adb-relogin --wait-approve 30`，在 QQ 授权页
     点「切换账号」登录另一个 QQ，脚本等你 30 秒后再点「同意」）；
  2) 再跑一次本脚本 —— 新账号会得到自己的票据/二维码/token 文件（--account 名字）。

用法：
  # 只从现有抓包文件重新出票（不碰手机）
  python3 auto_ticket.py --flows /tmp/lpx4/mitm6.flows --qr qr.png --serve --port 18765 --public-host 192.168.2.1

  # 自动：手机退出登录 → QQ 授权 → 抓包 → 出票 → 出二维码
  python3 auto_ticket.py --adb-relogin --flows /tmp/lpx4/mitm6.flows --account other --qr other.png --serve --port 18766

  # 出票后直接换 token
  python3 auto_ticket.py --flows /tmp/lpx4/mitm6.flows --direct
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quick_login_qr as q  # noqa: E402
from Crypto.Cipher import AES  # noqa: E402
from Crypto.Util.Padding import unpad  # noqa: E402

DEFAULT_MITM_PY = os.environ.get("MITM_PYTHON", "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3")
DEFAULT_FLOWS = os.environ.get("MITM_FLOWS", "/tmp/lpx4/mitm6.flows")
CAPTURE_DIR = Path.home() / ".lepao" / "captures"
TICKET_DIR = Path.home() / ".lepao" / "tickets"
APP = "com.lptiyu.tanke"


# ───────────────────────── adb UI 驱动 ─────────────────────────
def adb(*args: str, timeout: int = 40) -> str:
    r = subprocess.run(["adb", "shell", *args], capture_output=True, timeout=timeout)
    return r.stdout.decode("utf-8", "replace")


def cur_activity() -> str:
    out = adb("dumpsys", "activity", "activities")
    m = re.search(r"mResumedActivity:.*?([\w.]+/[\w.$]+)", out)
    return m.group(1) if m else ""


def dump_ui() -> str:
    for _ in range(3):
        adb("uiautomator", "dump", "/sdcard/ui.xml")
        xml = adb("cat", "/sdcard/ui.xml")
        if "<node" in xml:
            return xml
        time.sleep(1)
    return ""


def nodes(xml: str) -> list[dict]:
    out = []
    for m in re.finditer(r"<node\b[^>]*>", xml):
        tag = m.group(0)
        g = lambda k: (re.search(rf'{k}="([^"]*)"', tag) or [None, ""])[1]  # noqa: E731
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        if not b:
            continue
        x1, y1, x2, y2 = map(int, b.groups())
        out.append({"text": g("text"), "desc": g("content-desc"), "rid": g("resource-id"),
                    "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2, "w": x2 - x1, "h": y2 - y1})
    return out


def tap(x: int, y: int) -> None:
    adb("input", "tap", str(x), str(y))


def wait_for(pred, timeout: float, interval: float = 1.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False


def _find(ns: list[dict], text: str, min_w: int = 0, min_h: int = 0) -> dict | None:
    for n in ns:
        if n["text"] == text and n["w"] >= min_w and n["h"] >= min_h:
            return n
    return None


def _dismiss_kicked_dialog() -> bool:
    """被顶下线弹窗「该账号已在其他手机登录，您已被下线！」→ 点「我知道了」。"""
    xml = dump_ui()
    ns = nodes(xml)
    btn = _find(ns, "我知道了")
    if not btn:
        return False
    print("[ui] 检测到下线弹窗，点「我知道了」")
    tap(btn["cx"], btn["cy"])
    time.sleep(2.0)
    return True


def _tap_qq_login_button() -> bool:
    """在 BeforeLoginActivity / LoginHomeActivity 上点「QQ登录」大按钮。"""
    xml = dump_ui()
    ns = nodes(xml)
    # 若登录首页有协议勾选框且未勾选，先勾上
    chk = next((n for n in ns if n["text"] in ("我已阅读并同意《用户协议》和《隐私政策》",) and n["w"] < 100), None)
    if chk:
        tap(chk["cx"], chk["cy"])
        time.sleep(0.5)
    qq = _find(ns, "QQ登录", min_w=600)
    if not qq:
        print("[ui] 没找到「QQ登录」大按钮")
        return False
    tap(qq["cx"], qq["cy"])
    time.sleep(3.5)
    return True


def adb_relogin(wait_approve: int = 0, dry: bool = False) -> bool:
    """手机 App：我的 → 设置 → 退出登录 → QQ登录 → 同意。返回是否走完。"""
    print("[ui] 打开 App …")
    adb("monkey", "-p", APP, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(2.5)
    act = cur_activity()
    print("[ui] 当前 Activity:", act)
    _dismiss_kicked_dialog()
    act = cur_activity()
    print("[ui] 当前 Activity:", act)

    if "MainActivity" in act:
        # 我的 tab
        xml = dump_ui()
        mine = next((n for n in nodes(xml) if n["rid"].endswith("rl_mine")), None)
        if not mine:
            print("[ui] 没找到底部「我的」tab")
            return False
        tap(mine["cx"], mine["cy"])
        time.sleep(2.0)
        # 右上角设置 iv_title
        xml = dump_ui()
        title = next((n for n in nodes(xml) if n["rid"].endswith("iv_title")), None)
        if not title:
            print("[ui] 没找到右上角设置按钮 iv_title")
            return False
        tap(title["cx"], title["cy"])
        time.sleep(2.0)
        # 滚到「退出登录」
        out_btn = None
        for _ in range(5):
            xml = dump_ui()
            out_btn = _find(nodes(xml), "退出登录")
            if out_btn:
                break
            adb("input", "swipe", "720", "2400", "720", "900", "300")
            time.sleep(1.0)
        if not out_btn:
            print("[ui] 设置页没找到「退出登录」")
            return False
        tap(out_btn["cx"], out_btn["cy"])
        time.sleep(1.5)
        xml = dump_ui()
        ok = _find(nodes(xml), "确定")
        if not ok:
            print("[ui] 没出现「确定退出吗？」弹窗")
            return False
        tap(ok["cx"], ok["cy"])
        time.sleep(3.0)
        print("[ui] 已退出登录，当前 Activity:", cur_activity())
        _dismiss_kicked_dialog()
    elif "BeforeLoginActivity" in act or "LoginHomeActivity" in act or "LoginActivity" in act:
        print("[ui] App 当前已是未登录状态，直接走登录")
    else:
        print("[ui] 不认识的界面，无法自动继续:", act)
        return False

    if dry:
        print("[ui] dry-run：到此为止，不点 QQ登录")
        return True
    if not _tap_qq_login_button():
        return False
    print("[ui] 当前 Activity:", cur_activity())
    # QQ 授权页：等「同意」出现
    if not wait_for(lambda: _find(nodes(dump_ui()), "同意") is not None, 12, 1.2):
        print("[ui] 没等到 QQ 授权页的「同意」按钮")
        return False
    if wait_approve:
        print(f"[ui] 等你 {wait_approve}s：可在手机上点「切换账号」登录另一个 QQ 后再等脚本自动点同意 …")
        time.sleep(wait_approve)
    xml = dump_ui()
    ok = _find(nodes(xml), "同意")
    if not ok:
        print("[ui] 「同意」按钮消失")
        return False
    tap(ok["cx"], ok["cy"])
    time.sleep(1.0)
    print("[ui] 已点同意，等待回到 App 主界面 …")
    ok2 = wait_for(lambda: "MainActivity" in cur_activity(), 25, 1.2)
    time.sleep(2.5)
    print("[ui] 回到主界面:", ok2, cur_activity())
    return ok2


# ───────────────────────── 抓包 → 明文 ─────────────────────────
def decrypt_request_body(req_text: str) -> dict:
    """mitm 抓到的请求文本 → 取 body 里的 key= 密文 → AES-128-CBC 解密 → JSON dict。"""
    body = req_text.split("\r\n\r\n", 1)[-1] if "\r\n\r\n" in req_text else req_text
    body = body.strip()
    if body.startswith("key="):
        body = body[4:]
    raw = base64.b64decode(urllib.parse.unquote(body))
    pt = unpad(AES.new(q.JSON_AES_KEY, AES.MODE_CBC, q.JSON_AES_IV).decrypt(raw), 16)
    return json.loads(pt.decode("utf-8"))


def latest_capture(flows: str, mitm_py: str, needle: str = "quickLoginV339") -> dict:
    helper = str(Path(__file__).resolve().parent / "_latest_flow.py")
    r = subprocess.run([mitm_py, helper, flows, needle], capture_output=True, timeout=120)
    txt = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode != 0 or txt in ("", "null"):
        raise RuntimeError(f"flows 里没找到 {needle}（rc={r.returncode}）: {r.stderr.decode('utf-8','replace')[-300:]}")
    flow = json.loads(txt)
    plain = decrypt_request_body(flow["req"])
    resp = json.loads(flow["resp"]) if flow.get("resp") else {}
    return {"flow": flow, "plain": plain, "resp": resp}


def main() -> None:
    ap = argparse.ArgumentParser(description="一条命令重新出票：adb 重新授权 + 抓包取明文 + 票据/二维码/token")
    ap.add_argument("--flows", default=DEFAULT_FLOWS, help="mitmdump 的 .flows 文件（写模式）")
    ap.add_argument("--mitm-python", default=DEFAULT_MITM_PY, help="装有 mitmproxy 的 python")
    ap.add_argument("--needle", default="quickLoginV339")
    ap.add_argument("--adb-relogin", action="store_true", help="先自动操作手机：退出登录 → QQ登录 → 同意")
    ap.add_argument("--wait-approve", type=int, default=0, help="到 QQ 授权页后等 N 秒再点同意（留时间切换 QQ 账号）")
    ap.add_argument("--dry", action="store_true", help="只走到点 QQ登录 之前（测试 UI 流程）")
    ap.add_argument("--account", default=None, help="账号名：token→~/.lepao/accounts/<name>.json，票→~/.lepao/tickets/<name>.txt")
    ap.add_argument("--qr", default=None, help="二维码 PNG 输出路径")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=18765)
    ap.add_argument("--public-host", default=None)
    ap.add_argument("--direct", action="store_true", help="出票后直接调用换 token")
    ap.add_argument("--skip-capture", action="store_true", help="配合 --adb-relogin：不重新出票，只用已有票据")
    args = ap.parse_args()

    if args.adb_relogin:
        if not adb_relogin(wait_approve=args.wait_approve, dry=args.dry):
            sys.exit(1)
        if args.dry:
            return
    if args.skip_capture:
        tk = TICKET_DIR / (args.account or "default")
        ticket = tk.read_text().strip()
    else:
        cap = latest_capture(args.flows, args.mitm_python, args.needle)
        plain = cap["plain"]
        sign_ok = q.sign_of(plain) == plain.get("sign")
        print(f"[cap] 最新 {args.needle}: nonce={plain.get('nonce')} type={plain.get('type')} nick={plain.get('nick_name')} "
              f"ts={plain.get('timestamp')} sign_match={sign_ok}")
        if not sign_ok:
            print("[warn] 捕获明文重算签名不一致，票据可能不可用")
        # 保存捕获明文（含凭证，放 ~/.lepao 下）
        CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        TICKET_DIR.mkdir(parents=True, exist_ok=True)
        name = args.account or ("qq" if plain.get("type") == "2" else f"type{plain.get('type')}")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        cap_file = CAPTURE_DIR / f"{name}_{stamp}.json"
        cap_file.write_text(json.dumps(plain, ensure_ascii=False, indent=1))
        ticket = q.make_ticket(plain)
        (TICKET_DIR / name).write_text(ticket)
        print(f"[cap] 明文已存 {cap_file}（{len(ticket)} 字符票据 → {TICKET_DIR / name}）")

    if args.direct:
        for attempt in range(4):
            outer = q.call_quick_login(q.load_ticket(ticket))
            if outer.get("info") == "请稍后重试!" and attempt < 3:
                print(f"[wait] 限频「请稍后重试!」，{15 * (attempt + 1)}s 后重试 …")
                time.sleep(15 * (attempt + 1))
                continue
            break
        print(json.dumps({k: v for k, v in outer.items() if k != "data"}, ensure_ascii=False))
        if outer.get("status") == 1 and isinstance(outer.get("data"), dict):
            q.TOKEN_OUT = q.token_path(args.account)
            saved = q.save_tokens(outer["data"], device=q.load_ticket(ticket).get("mobileDeviceId"))
            print(f"[ok] {saved['name']} uid={saved['uid']} → {q.TOKEN_OUT}")
        else:
            print("[fail]", outer.get("info"))
        return

    host = args.public_host or q.lan_ip()
    link = f"http://{host}:{args.port}/t/{ticket}"
    print("[link]", link[:90] + "…")
    if args.qr or args.serve:
        q.render_qr(link, args.qr)
    if args.serve:
        q.TOKEN_OUT = q.token_path(args.account)
        state: dict = {}
        srv = q._Server(("0.0.0.0", args.port), q.make_handler(ticket, state))
        print(f"[serve] http://0.0.0.0:{args.port}  token → {q.TOKEN_OUT}")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\n[serve] stopped")


if __name__ == "__main__":
    main()
