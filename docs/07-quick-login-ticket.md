# 跨机登录：QQ / 微信 授权凭证票据 → 二维码 / 链接 → 任意机器换取乐跑 token

> 真机实测 2026-12-23 01:32–02:02（账号 `殇.` uid 22136346，设备 `6a85fd79-6475-40ba-95c3-9fa4b2dea10d`）。
> 结论：**QQ 授权登录已完全打通跨机换取 token**；微信分支服务端存在（`type=3`），但需要一次「微信授权成功」的凭证才能生成票据。

## 1. 接口

| 项 | 值 |
|---|---|
| 接口 | `POST https://api2.lptiyu.com/v3/api.php/Login/quickLoginV339` |
| 协议 | 新协议 JSON-AES：明文 JSON → AES-128-CBC/PKCS7（key/iv = 05 里那组 16 字符常量）→ base64 → body `key=<urlencode>` |
| UA | `Dalvik/2.1.0 (Linux; U; Android 12; LM-G820N Build/SKQ1.211103.001)` |
| 响应 | `{"data": base64(AES), "status":1, "info":"", "is_encrypt":1}`，`data` 用响应组 AES key/iv 解出 |

### 请求明文（765 字节，一次真实 QQ 登录）

```json
{"accesstoken":"<QQ access_token>\n","avatar_url":"http://thirdqq.qlogo.cn/ek_qqapp/.../100","lpm7":"<110字符base64>\n",
 "mobileDeviceId":"6a85fd79-6475-40ba-95c3-9fa4b2dea10d","mobileModel":"LM-G820N","mobileOsVersion":"12",
 "nick_name":"殇.","nonce":"825196","openid":"<64字符openid>\n","ostype":"1","school_id":"0",
 "timestamp":"1797961971","token":"<上次登录的 access_token>","type":"2","uid":"1","version":"233","version_name":"4.3.3",
 "sign":"<md5 hex>"}
```

- `type`：`1` 手机号（实测 →「手机号不能为空!」）、`2` QQ（可用）、`3` 微信分支（实测 →「openid或accesstoken参数无效」）、`4/5…` →「登录类型无效!」。
- `accesstoken` / `openid` / `lpm7` 末尾都带 `\n`，参与签名时原样拼接。
- `lpm7` 每次登录都变（80 字节原始数据的 base64），是否必需未单独验证；**沿用捕获值**最稳。
- `nonce`：**必须沿用捕获值**（见 §3）。
- `timestamp`：本机当前秒级时间，**改时间后重新签名即可**（同一 nonce 可重复使用）。

### 签名（实测与捕获 sign 逐字节吻合）

```
sign = md5( JSON_SALT + "".join(k + v for k in sorted(params) if k not in {"mobileDeviceId","sign","nick_name","avatar_url"}) )
```

- `JSON_SALT` = 内存快照里那段 16 字符常量（见 05，环境变量 `LEPAO_JSON_SALT`）。
- 排除 `mobileDeviceId`；含它 →「非法请求」。`nick_name`/`avatar_url` 同样排除。

### 响应 data（解密后）

```json
{"uid":"22136346","phone":"","openid":"AB3C46FC07B902A338F461D972350A46","name":"殇.","hx_uid":"22136346","hx_pwd":"d41d8cd98f00b204e9800998ecf8427e",
 "access_token":"<32位>","refresh_token":"<32位>","refresh_expire":1800640474,
 "img":"https://data.lptiyu.com/Public/Upload/pic/default_user_avater.jpg?Expires=...&OSSAccessKeyId=...",
 "is_student":0,"role":0,"is_admin":0,"has_san":1}
```

`hx_pwd = md5("")`。`access_token` 就是后续接口的 `token`（App 登录后的 `getUnreadMessageNumV330` / `User/User` 等直接用它），`refresh_token` 用于 `Login/RefreshToken` 续期（`refresh_expire` 约 30 天后）。

## 2. 跨机实测记录（2026-12-23）

| 时间 | 动作 | 结果 |
|---|---|---|
| 01:32:30 | 手机 App QQ 授权登录 | 抓到 `quickLoginV339`（nonce 958091）→ 得到 token（旧） |
| 01:41 | 用旧 QQ token 从 Mac 调用（改 timestamp，保留 nonce 958091） | 「登录openid不能为空!」——QQ 侧查 `graph.qq.com/oauth2.0/me` 返回 `{"error":100013,"access_token is illegal"}`（约 15 分钟后失效） |
| 01:51 | App 退出登录 → 01:53 QQ 重新授权 | 新捕获 nonce **825196**、新 QQ accesstoken/openid |
| 01:54:10 | Mac：原样重放 | 「非法请求2」（防重放） |
| 01:54:10 | Mac：只改 timestamp（保留 nonce 825196） | **status 1 成功** |
| 01:54:10 | Mac：只改 nonce（随机 6 位） | 「登录openid不能为空!」 |
| 01:54:35 | Mac：随机 nonce | 「登录openid不能为空!」 |
| 01:54:35 | Mac：捕获 nonce 825196 + 新 timestamp | **status 1 成功** |
| 01:54:59 | 交替测试：随机 nonce / 825196 / 随机 / 825196 | 随机→openid 空；825196→成功；随机→openid 空；825196→「请稍后重试!」（限频） |
| 01:57:06 | 改 `type` 探测 | `3`→「openid或accesstoken参数无效」；`4/5`→「登录类型无效!」 |
| 01:58:05 | 票据文件 `--direct` | status 1，拿到新 token |
| 01:58:39 | 本地 HTTP 服务 `GET /t/<ticket>`（模拟扫码打开链接） | 页面「✅ 登录成功（QQ授权）」，写入 `~/.lepao/token.json` |
| 02:02:12 | **手机 curl 访问 `http://192.168.2.1:18765/t/<ticket>`** | 「✅ 登录成功（QQ授权）」 |
| 02:02:19 | `apk_client.py --local form User/User` 用新 token | **status 1**（name 殇.，points 40）；`Run2/beforeRunV260` status 1 |

### 错误信息对照

| info | 含义 |
|---|---|
| `非法请求` | sign 错（含了 `mobileDeviceId` / 没排除 `nick_name,avatar_url` / salt 错） |
| `非法请求2` | 同一请求原样重放（nonce+sign 命中防重放） |
| `登录类型无效!` | `type` 不在 1/2/3 |
| `手机号不能为空!` | `type=1` 手机号登录分支 |
| `登录openid不能为空!` | QQ 分支：服务端拿 QQ accesstoken 查 openid 失败（token 失效），**或 nonce 不是捕获值** |
| `openid或accesstoken参数无效` | `type=3`（微信）分支，参数不是有效微信凭证 |
| `请稍后重试!` | 同 nonce 连续调用触发限频 |

## 3. 会话绑定

- **绑 `mobileDeviceId`**：登录用的设备 ID 必须与后续接口请求里的 `mobileDeviceId` 一致，否则 `101 登录信息失效`。`quick_login_qr.py` 已把票据里的 `mobileDeviceId` 写进 `~/.lepao/token.json`，`apk_client.py` 已修复为从 token.json 读取该设备 ID。
- **不绑出口 IP**：同一 token 在 Mac 直连、手机 curl（不同出口 IP）调用均 status 1。
- 新登录会签发新 token；旧 token 可能被轮换（App 端 `Login/RefreshToken` 也会轮换），以最新一次为准。

## 4. 票据（ticket）

- 内容 = 一次真机 `quickLoginV339` 明文里除 `timestamp/sign` 外的全部字段 → JSON → zlib → base64url（706 字符）。
- 含 `accesstoken / openid / nonce / lpm7 / mobileDeviceId / avatar_url / nick_name / token / uid / version / …`。
- **票据等同登录凭证，不要提交到公开仓库、不要外发**；本仓库不包含任何真实票据或真机明文。
- 二维码内容 = `http://<HOST>:<PORT>/t/<ticket>`；手机相机 / 微信 / QQ 扫码打开该链接即可（同一局域网）。也可把链接直接发给任意能访问该服务的机器。

## 5. 用法

```bash
# 0) 前置：从真机抓一次 quickLoginV339 明文（mitmproxy 解密，见 05），或由脚本保存为 capture.json
# 1) 生成票据
python3 client/quick_login_qr.py --from-capture capture.json --make-ticket ticket.txt
# 2) 本机直接换 token（不经二维码）
python3 client/quick_login_qr.py --ticket-file ticket.txt --direct
# 3) 起本地扫码服务 + 二维码（手机扫码 → 打开链接即完成登录 → 写 ~/.lepao/token.json）
python3 client/quick_login_qr.py --ticket-file ticket.txt --serve --port 18765 --public-host 192.168.2.1 --qr qr.png
# 4) 只出链接 / 二维码
python3 client/quick_login_qr.py --ticket-file ticket.txt --print-link --qr qr.png
```

服务端路由：`GET /`（说明）→ `GET /t/<ticket>`（解票据 → 重新签名 + 当前 timestamp → 调 `quickLoginV339` → 成功则保存 token 并返回账号信息页；失败返回 `info` 原因）。

## 6. 微信（type=3）现状

- 服务端存在 `type=3` 分支（`openid或accesstoken参数无效`），与 QQ 同一接口。
- 本机手机微信 App 处于未登录状态，App 里点「微信登录」直接 toast「授权失败」，**没有产生任何微信授权凭证**，因此目前拿不到可用的微信 `accesstoken/openid/nonce/lpm7`。
- 一旦在手机上微信登录成功、App 微信授权通过，用同样方式抓一次 `quickLoginV339`（或微信登录对应接口）的明文，即可用同一工具生成 `type=3` 票据/二维码，无需改代码。
- 微信与 QQ 的差异：`accesstoken/openid` 来源不同（微信 OAuth 的 access_token + openid），其余字段（nonce/lpm7/设备信息/签名）结构一致。
