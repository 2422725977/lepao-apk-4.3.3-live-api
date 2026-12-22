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
| [`client/apk_client.py`](client/apk_client.py) | 可运行客户端：双协议（`json` / `form`）+ 签名 + 响应解密，支持 `--local` 直连与 `adb shell curl` |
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

## 一句话结论

- **两套协议都通了**：旧协议 `md5(sorted k+v + SIGN_KEY)` 明文 form；新协议 `key=base64(AES-128-CBC(JSON))` + `sign=md5(SALT + 排序拼接排除 mobileDeviceId/sign)`（详见 05）。
- **能直调（新协议）**：`Run2/beforeRunV260`、`report/getOssSts`、`Login/RefreshToken`（抓包确认）。
- **能直调（旧协议）**：`User/User`、`WpIndex/getOssSts`、`Message/…`、`Run/getTimestampV278`、`Run/setRunZone`、`Run/recordDetailV270` 等（多数需业务参数，空参提示见 03 §四）。
- **仍待抓**：`Run/setRunZone` 的 zone 键名、`Run/stopRunV278` 的完整业务体与 `flag` 头、`Run/getTimestampV278` 的「认证信息不全」原因 —— 需要 App 里点一次「开始乐跑」抓 2→4→8 的明文参数。
