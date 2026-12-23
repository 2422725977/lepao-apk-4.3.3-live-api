# 步道乐跑 Android 4.3.3 真机协议与实测接口

`com.lptiyu.tanke` v4.3.3（versionCode 233）真机抓包（mitmproxy，2026-12-22）+ 内存快照（2026-12-23）还原的 **APK 双协议、接口、跑步链路**。

> 配套仓库：[lepao-4.3.1-static-api-map](https://github.com/2422725977/lepao-4.3.1-static-api-map)（4.3.1 静态分析、小程序协议、跑步轨迹引擎）。
> 本仓库只收「真机实测」的内容：协议、解密后的响应、可运行客户端、接口探测。

## 目录

| 路径 | 内容 |
|---|---|
| [`docs/01-apk-protocol.md`](docs/01-apk-protocol.md) | 两套协议总览：旧协议明文 form + sign、新协议 `key=` JSON-AES、响应解密、与小程序协议的差异 |
| [`docs/02-live-endpoints.md`](docs/02-live-endpoints.md) | 实测接口 + 可调接口 + 响应字段 |
| [`docs/03-run-flow.md`](docs/03-run-flow.md) | 跑步链路、`beforeRunV260` / `getOssSts` 实测响应、2026-12-23 接口探测表、仍缺的参数 |
| [`docs/04-login-and-token.md`](docs/04-login-and-token.md) | QQ/微信登录、MMKV token、token 轮换、出口 IP 绑定、扫码线索 |
| [`docs/05-key-encryption.md`](docs/05-key-encryption.md) | **`key=` 密文已解出**：AES-128-CBC 静态 key/iv、salt 签名公式、内存快照取法、验证矩阵 |
| [`docs/06-qr-login.md`](docs/06-qr-login.md) | **扫码登录电脑后台（lerun.lptiyu.com）链路已打通**：createCode → `SchoolAdmin/loginAdmin(ticket)` → checkCode；本机 `--confirm` 免手机扫；实测普通账号被拒「你不是管理员」 |
| [`client/apk_client.py`](client/apk_client.py) | 可运行客户端：双协议（`json` / `form`）+ 签名 + 响应解密，支持 `--local` 直连与 `adb shell curl` |
| `apk_client.py --refresh` | 登录态续期：`Login/RefreshToken`（JSON 协议）换新 access/refresh 并写回账号文件（实测 status 1） |
| [`client/accounts.py`](client/accounts.py) | **多客户账号管理**：`list` 列出所有账号/到期、`check` 逐个验活、`refresh` 批量续期；配合 `auto_ticket.py --account NAME` 一客户一文件 |
| [`client/remote_auth.py`](client/remote_auth.py) | **远程授权**：起 scrcpy + 停在 QQ 授权页 N 秒给客户自己点同意 → 自动抓票出 token（`--account` `--wait` `--tailscale`） |
| [`docs/09-remote-authorize.md`](docs/09-remote-authorize.md) | 远程授权三种方式 + 实测：`lpm7` 可省、`nonce` 可改、只剩 30s 限频 |
| [`docs/08-duipao-multi-account.md`](docs/08-duipao-multi-account.md) | 代跑多客户流程：收新客户（客户本人 QQ 授权）→ 管理 → 续期 |
| [`docs/07-quick-login-ticket.md`](docs/07-quick-login-ticket.md) | **跨机登录（QQ/微信授权凭证票据 → 二维码/链接 → 任意机器换 token）**：`quickLoginV339` 明文、签名、nonce/lpm7、错误对照、实测记录、微信 `type=3` 现状 |
| [`client/qr_login.py`](client/qr_login.py) | 电脑后台扫码登录：起票 / 渲染二维码 / `--confirm` 本机确认 / 轮询 checkCode / 保存后台会话 |
| [`client/quick_login_qr.py`](client/quick_login_qr.py) | **跨机登录**：真机捕获明文 → 票据（zlib+base64url）→ 二维码/链接 → 本地 HTTP 服务自动调 `quickLoginV339` 换 token；`--account` 多账号 |
| [`client/auto_ticket.py`](client/auto_ticket.py) | **一条命令重新出票**：adb 自动 退出登录→QQ授权→同意，从 mitmdump flows 取最新 `quickLoginV339` → 解密 → 新票据/二维码/token（`--adb-relogin` `--account` `--serve` `--direct`） |
| [`client/_latest_flow.py`](client/_latest_flow.py) | 辅助：用装有 mitmproxy 的解释器读 `.flows` 文件，输出最新一条匹配请求 |
| [`data/live_capture.json`](data/live_capture.json) | 抓包请求参数键 + 解密响应（已脱敏） |
| [`data/probe_results.json`](data/probe_results.json) | 2026-12-23 跑步面接口空参探测结果（status/info/404） |
| [`data/endpoints.csv`](data/endpoints.csv) | 4.3.1 字符串表恢复的完整接口表（347 行） |

## 快速开始

```bash
pip install pycryptodome
export LEPAO_AES_KEY=... LEPAO_AES_IV=... LEPAO_SIGN_KEY=...          # 响应解密 + 旧协议签名
export LEPAO_JSON_AES_KEY=... LEPAO_JSON_AES_IV=... LEPAO_JSON_SALT=... # 新协议 key= 加密与签名
export LEPAO_UID=... LEPAO_TOKEN=...                                    # 最新 token，或写 ~/.lepao/token.json

# 新协议（key= 密文）
python3 client/apk_client.py --local json Run2/beforeRunV260
python3 client/apk_client.py --local json report/getOssSts

# 旧协议（明文 form）
python3 client/apk_client.py --local form User/User
python3 client/apk_client.py --local form Run/recordDetailV270 '{"record_id":"123"}'
```

- 默认 `phone_call` 走 `adb shell curl`；`--local` 本机直连（实测新协议本机可直连成功，旧协议部分接口绑出口）。
- token 会被 App 的 `Login/RefreshToken` 轮换，旧 token 立即 `101/102`，必须用**最新一次**抓包/MMKV 里的 token。

## 扫码登录（电脑后台 lerun.lptiyu.com）

```bash
python3 client/qr_login.py --out qr.png --poll            # 起票+出二维码，等手机 App 扫
python3 client/qr_login.py --out qr.png --poll --confirm  # 不用手机：本机 apk_client 直接调 loginAdmin 绑票
```

- 三步：`createCode`（返回 32 位 hex，即二维码内容）→ 已登录账号调 `/v3/api.php/SchoolAdmin/loginAdmin`（旧协议 form，额外字段 `ticket=<code>`，`mobileDeviceId` 必须与 token 绑定设备一致，否则 101）→ `checkCode {code, schoolID}` 轮询（`4` 等待 / `1` 成功发后台会话 cookie / `0` 失败）。
- 实测（2026-12-23 00:58，账号 `殇.` uid 22136346）：`loginAdmin` → `{"status":1}`，`checkCode` → `{"code":0,"msg":"你不是管理员"}`。电脑后台只放行**学校管理员**，普通学生账号走不通。
- 乐跑 App 的「二维码登录」就是登录这个电脑管理后台（`QrLoginActivity` 标题「扫码登录电脑后台」）；详见 [`docs/06-qr-login.md`](docs/06-qr-login.md)。

## 跨机登录（QQ/微信授权凭证 → 二维码/链接 → 任意机器换 token）

```bash
python3 client/quick_login_qr.py --from-capture capture.json --make-ticket ticket.txt   # 真机 quickLoginV339 明文 → 票据
python3 client/quick_login_qr.py --ticket-file ticket.txt --direct                      # 本机直接换 token
python3 client/quick_login_qr.py --ticket-file ticket.txt --serve --port 18765 --public-host 192.168.2.1 --qr qr.png  # 扫码/打开链接即登录
```

- 实测（2026-12-23 02:02）：票据二维码链接在**手机 curl 打开** → 页面「✅ 登录成功（QQ授权）」→ token 写入 `~/.lepao/token.json` → `apk_client.py --local form User/User` status 1。
- 会话只绑 `mobileDeviceId`（不绑出口 IP）；票据含 QQ accesstoken/openid/nonce/lpm7，等同凭证，勿公开。
- 微信：服务端有 `type=3` 分支（「openid或accesstoken参数无效」），需一次微信授权成功的凭证才能生成票据（本机微信未登录，App 微信授权失败）。详见 [`docs/07-quick-login-ticket.md`](docs/07-quick-login-ticket.md)。
- **一票一账号**：票据绑定授权它的 QQ 账号（殇.）；别的账号要用得自己授权一次生成自己的票。`--account NAME` 让多账号 token 并存于 `~/.lepao/accounts/NAME.json`（`LEPAO_ACCOUNT=NAME` 选用）。
- **自动重新出票**：`python3 client/auto_ticket.py --adb-relogin --flows /tmp/lpx4/mitm6.flows --account qq --direct`（实测 02:08 走通）；直连遇「请稍后重试!」自动退避重试。

## 一句话结论

- **两套协议都通了**：旧协议 `md5(sorted k+v + SIGN_KEY)` 明文 form；新协议 `key=base64(AES-128-CBC(JSON))` + `sign=md5(SALT + 排序拼接排除 mobileDeviceId/sign)`（详见 05）。
- **能直调（新协议）**：`Run2/beforeRunV260`、`report/getOssSts`、`Login/RefreshToken`（抓包确认）。
- **能直调（旧协议）**：`User/User`、`WpIndex/getOssSts`、`Message/…`、`Run/getTimestampV278`、`Run/setRunZone`、`Run/recordDetailV270` 等（多数需业务参数，空参提示见 03 §四）。
- **仍待抓**：`Run/setRunZone` 的 zone 键名、`Run/stopRunV278` 的完整业务体与 `flag` 头、`Run/getTimestampV278` 的「认证信息不全」原因 —— 需要 App 里点一次「开始乐跑」抓 2→4→8 的明文参数。
- **扫码登录**：电脑后台链路三步全部跑通（见 06），卡在账号不是学校管理员（`checkCode` 回「你不是管理员」）。
- **跨机登录（07）**：QQ 授权凭证票据 → 二维码/链接 → 任意机器换 token 已打通（`quickLoginV339`，JSON-AES + salt 签名，nonce 须沿用捕获值，绑 mobileDeviceId 不绑 IP）；微信分支 `type=3` 待微信授权成功后的凭证。

| docs/10 | QQ 网页 OAuth 远程授权：relay.mjs 远程浏览器 + qq-catcher.apk 接收器 + qq_web_login.py 换 token |
