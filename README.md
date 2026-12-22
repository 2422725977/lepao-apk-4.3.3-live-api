# 步道乐跑 Android 4.3.3 真机协议与实测接口

`com.lptiyu.tanke` v4.3.3（versionCode 233）真机抓包（mitmproxy，2026-12-22）还原的 **APK 协议、接口、跑步链路现状**。

> 配套仓库：[lepao-4.3.1-static-api-map](https://github.com/2422725977/lepao-4.3.1-static-api-map)（4.3.1 静态分析、小程序协议、跑步轨迹引擎）。
> 本仓库只收「真机实测」的内容：协议、解密后的响应、可运行客户端、卡点。

## 目录

| 路径 | 内容 |
|---|---|
| [`docs/01-apk-protocol.md`](docs/01-apk-protocol.md) | APK 明文 form 协议、sign 算法、AES 响应解密、与小程序协议的差异、`key=` 密文接口 |
| [`docs/02-live-endpoints.md`](docs/02-live-endpoints.md) | 10 个实测接口 + 明文可调接口 + 响应字段 |
| [`docs/03-run-flow.md`](docs/03-run-flow.md) | 跑步链路、`beforeRunV260` / `getOssSts` 实测响应、卡点 |
| [`docs/04-login-and-token.md`](docs/04-login-and-token.md) | QQ/微信登录、MMKV token、token 轮换、出口 IP 绑定、扫码线索 |
| [`docs/05-key-encryption.md`](docs/05-key-encryption.md) | `key=` 密文的已知与已排除尝试 |
| [`client/apk_client.py`](client/apk_client.py) | 可运行客户端：签名 + 手机 curl 调用 + 响应解密 |
| [`data/live_capture.json`](data/live_capture.json) | 抓包请求参数键 + 解密响应（已脱敏） |
| [`data/endpoints.csv`](data/endpoints.csv) | 4.3.1 字符串表恢复的完整接口表（347 行） |

## 快速开始

```bash
pip install pycryptodome
export LEPAO_AES_KEY=... LEPAO_AES_IV=... LEPAO_SIGN_KEY=...   # 与旧仓库同一组，已脱敏
export LEPAO_UID=... LEPAO_TOKEN=...                            # 或写 ~/.lepao/token.json

python3 client/apk_client.py User/User
# {"status": 1, "data": {"name": "殇.", "points": "20", ...}}
```

- 默认走 `phone_call`：`adb shell curl`（手机出口 IP 才能用，见 04 §4）。
- `--local` 本机直连：token 绑出口，非手机 IP 会 101/102。
- token 会被 App 的 `Login/RefreshToken` 轮换，必须用**最新一次**抓包里的 token。

## 一句话结论

- **能读**：所有接口响应（AES 同一组 key/iv），10 个实测接口已解密。
- **能调（手机出口）**：明文参数接口 —— `User/User`、`Message/unreadMessageNumV220`、`Run/getRank`、`Run2/allRecordList`、`UserAccount/getQRCodeInfo` 等。
- **不能伪造**：请求体为 `key=<密文>` 的 `Login/RefreshToken`、`Run2/beforeRunV260`、`report/getOssSts` —— 密文算法未解出，跑步提交链路（`stopRunV278`）因此未打通。
