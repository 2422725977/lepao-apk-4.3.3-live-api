# 04 登录与 token（实测）

## 1. 登录入口（App 4.3.3）

`LoginHomeActivity` 只提供两个第三方登录：**微信登录 / QQ 登录**（需勾选同意用户协议/隐私政策）。
- 点微信登录 → 手机未装微信/授权失败 → toast「授权失败」；
- 点 QQ 登录 → 跳 `com.tencent.mobileqq/.activity.LoginActivity` → QQ 账号（已登录）→ 回 App 完成 OAuth → 登录成功。
- 短信验证码登录在 App 内不可用：本机 SIM 为 CMHK 漫游，状态 OUT_OF_SERVICE，收不到短信。

## 2. token 存放位置（MMKV）

```
/data/data/com.lptiyu.tanke/files/mmkv/
  ID        APP_KEY、appName、app_version_code=233、屏幕尺寸
  setting   第三方登录状态、isSplashRun 等
```
登录成功后 token 相关键出现在 `setting`（以及后续新增的 setting 文件）：
`access_token`（32 hex）、`refresh_token`、`refresh_expire`（unix 秒）、`user_openId`、`user_id`、`user_nickname`、`school_name` 等。
用 root 直接拷 `mmkv/` 目录再解析（MMKV 格式：varint 键长 + key + varint 值长 + value）即可拿到 token。

## 3. token 轮换（重要）

抓包可见 App 每次冷启动/回前台都会：
```
report/getOssSts (key=)
System/getIp (旧 token)
Login/RefreshToken (key=)  →  {uid, access_token, refresh_token, refresh_expire}
Advertise / Discover / Message / Run2/beforeRunV260 / system/update / User/User / Statuses/hotV300 (新 token)
```
- **access_token 每次 RefreshToken 后轮换**，旧 token 立即失效（`101 登录信息失效`）。
- 所以要用 API，必须用**最近一次**抓到的 token（或自己实现 RefreshToken，但它的请求体是 `key=` 密文，见 01 §5）。
- 实用做法：mitm 里过滤 `api2.lptiyu.com`，取最新一条明文请求（如 `User/User`）的 `uid/token/mobileDeviceId` 写入 `~/.lepao/token.json`。

## 4. 出口 IP 绑定（实测）

| 发起方 | 结果 |
|---|---|
| 本机（Clash 出口 81.31.232.74）带手机 token 明文协议 | `102 该账号已在其他手机登录，您已被下线！` |
| 本机（同出口）旧小程序协议 | `101 登录信息失效，请重新登录` |
| 手机 `adb shell curl`（手机出口）同 token | `status=1`，data 正常解密 |

→ 同一 token 只能从「手机出口」使用；本仓库客户端默认走 `adb shell curl`（`phone_call`）。

## 5. 扫码登录线索

`UserAccount/getQRCodeInfo`（明文可调）返回：
```
{uid, auth_status:0, student_num, name, nickname, avatar, qrcode_info:"<base64 32 字节>"}
```
`qrcode_info` 即二维码登录的票据（App「我的二维码」）。扫码确认登录的接口/参数尚未抓到（需要另一台设备扫码时抓包）。
