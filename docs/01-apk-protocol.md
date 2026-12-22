# 01 Android 4.3.3 真机协议（实测）

> 样本：`com.lptiyu.tanke` 4.3.3（versionCode 233），LG G8 / Android 12 / Magisk，2026-12-22 真机抓包。
> 抓包方式：手机全局 HTTP 代理 → mitmdump（系统 CA 已装进 tmpfs 的 cacerts），流量明文可见。
> 与旧仓库里「小程序协议」的差异在 §4。

## 1. 请求

```
POST https://api2.lptiyu.com/v3/api.php/<Module>/<method>
Content-Type: application/x-www-form-urlencoded;charset=UTF-8
User-Agent: Dalvik/2.1.0 (Linux; U; Android 12; LM-G820N Build/SKQ1.211103.001)
Accept-Encoding: gzip
Connection: close
Cookie: PHPSESSID=<会话cookie>
```

请求体是**明文** form（顺序即客户端拼装顺序）：

| 键 | 值示例 | 说明 |
|---|---|---|
| `version` | `233` | versionCode |
| `version_name` | `4.3.3` | versionName |
| `mobileModel` | `LM-G820N` | Build.MODEL |
| `mobileDeviceId` | `ffffffff-b4be-5c57-ffff-ffffef05ac4a` | 设备 UUID（App 生成） |
| `mobileOsVersion` | `12` | Android 版本 |
| `ostype` | `1` | **Android=1**（小程序协议是 5） |
| `school_id` | `0` | 未认证学校时为 0（自由跑） |
| `uid` | 8 位数字 | 账号 uid |
| `token` | 32 位 hex | access_token（会轮换，见 04） |
| `timestamp` | 10 位秒级 | 每次请求重新取 |
| `nonce` | 6 位数字 | 每次请求随机 |
| `sign` | 32 位 md5 hex | 见 §2 |
| 业务参数 | 视接口 | 见 02 |

**每次请求必须重新生成 `timestamp`/`nonce`/`sign`**：同一份 body 重放 → `{"status":0,"info":"非法请求2"}`（实测）。

## 2. 签名 sign（与小程序一致，已逐条复算验证）

```
concat = "".join(f"{k}{v}" for k, v in sorted(params.items()) if k != "sign")
sign   = md5(concat + SIGN_KEY).hexdigest()
```

- `SIGN_KEY` 为 12 位字符串（与旧仓库 `client/protocol.py` 同一把）。
- 实测 8 条明文请求（System/getIp、User/User、Message/…、Statuses/hotV300 等）全部复算命中。
- 不带 sign → `{"status":0,"info":"参数错误"}`；sign 错 → `{"status":0,"info":"非法请求"}`。

## 3. 响应

```json
{"status": 1, "info": "", "is_encrypt": 1, "data": "<base64>"}
```

- `data` 非空时 = `base64( AES-128-CBC( PKCS7( utf8(json) ) ) )`，**key/iv 与小程序协议同一组**（`AES_KEY`/`AES_IV`）。
- `status=1` 成功；`status=0` 业务/参数错误（`info` 给中文原因）；`status=100` 认证信息不全/服务异常；`status=101` 登录信息失效；`status=102` 账号已在其他手机登录（被下线）。
- 大响应（如 Statuses/hotV300 24 KB）可能带 gzip；curl 需 `--compressed` 或自行解压。
- 注意 `is_encrypt` 有时为 `null` 而 `data` 是明文数组（如 Advertise/getAllSchoolAdvertise 返回 `[]`）。

## 4. 与小程序协议（旧仓库 client/protocol.py）的差异

| 项 | 小程序 / 旧实现 | Android 4.3.3 实测 |
|---|---|---|
| 请求体 | `data=<AES密文>&…` | **明文 form**，无 data 字段 |
| ostype | 5 | 1 |
| UA | MicroMessenger iPhone | `Dalvik/2.1.0 (Linux; U; Android 12; …)` |
| sign | md5(sorted k+v + SIGN_KEY) | 相同 |
| 响应 data | AES-128-CBC 同一组 key/iv | 相同 |
| 出口 | 需与登录出口同一条链（101） | **同一 token 非手机出口 → 101/102**，手机 curl 可用 |

> 本机直连复现：同一 uid+token，用明文协议从本机（Clash 出口）请求 `User/User` → `102 该账号已在其他手机登录，您已被下线！`；旧小程序协议本机请求 → `101`。用 `adb shell curl`（手机出口）→ `status=1`，data 正常解密。

## 5. `key=` 加密体接口（新协议，已解出，详见 05）

以下接口的请求体只有一个字段 `key=<urlencode(base64 密文)>`，走的是另一套 **JSON-AES** 协议（明文 form 直发 → `{"status":0,"info":"非法请求"}`）：

| 接口 | 说明 |
|---|---|
| `Login/RefreshToken` | 换 token（每次 App 刷新都会调用） |
| `Run2/beforeRunV260` | 开跑前会话（跑步链路必需） |
| `report/getOssSts` | OSS STS 临时凭证（上传轨迹必需） |

- 密文 = `AES-128-CBC/PKCS5`，key/iv 是 App 内存里的两段 16 字节常量（**非**小程序那组 `AES_KEY/AES_IV`）；明文是按键排序的 JSON（含 `lpm7`、`mobileDeviceId`、`mobileModel`、`mobileOsVersion`、`nonce`、`ostype`、`school_id`、`timestamp`、`token`、`uid`、`version`、`version_name`、`sign`）。
- `sign = md5( SALT + "".join(k+v for k in sorted(params) if k not in ("mobileDeviceId","sign")) )`，SALT 为 16 字符内存常量。
- 实测：`Run2/beforeRunV260`、`report/getOssSts` 用新协议直调均成功并解出响应；`lpm7` 可省略；sign 里带上 `mobileDeviceId` 会被判 `非法请求`。
- 响应 `data` 仍是 01 §3 的同一组 `AES_KEY/AES_IV`。
- 算法、验证矩阵、内存快照取法见 [05-key-encryption.md](05-key-encryption.md)，客户端见 `client/apk_client.py --local json <path>`。

> 注意：旧协议（明文 form + `md5(concat + SIGN_KEY)`）仍然有效，两套协议按接口分工，见 05 §5。
