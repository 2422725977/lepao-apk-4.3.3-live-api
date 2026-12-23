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

## 7. 多账号：一个票据只对应一个账号

- 票据里的 `accesstoken / openid / nonce / lpm7` 全部来自**某一次 QQ 授权**，所以一张二维码只能登出**授权它的那个账号**（实测：殇.，uid 22136346）。别人扫这张码，登录的仍是殇.，不会变成他自己的账号。
- 要让另一个账号登录：用那个账号走一次 QQ 授权 → 生成属于它的票据/二维码。工具已支持多账号并存：
  - `--account NAME`：token 写 `~/.lepao/accounts/NAME.json`；票据写 `~/.lepao/tickets/NAME`；捕获明文存 `~/.lepao/captures/NAME_<时间>.json`。
  - 调用时 `LEPAO_ACCOUNT=NAME python3 apk_client.py --local form User/User`（默认仍读 `~/.lepao/token.json`）。
- 换账号操作：手机 QQ 登录目标账号 → App 里 `--adb-relogin --wait-approve 30`（脚本停在 QQ 授权页 30 秒，期间点「切换账号」登录另一个 QQ，时间到自动点同意）→ 自动抓包出票。

## 8. 一条命令重新出票（auto_ticket.py）

```bash
cd client
# A) 不碰手机：从 mitmdump 的 flows 文件里取最新一条 quickLoginV339 → 出票 → 出二维码/服务
python3 auto_ticket.py --flows /tmp/lpx4/mitm6.flows --account qq --qr qr.png --serve --port 18765 --public-host 192.168.2.1

# B) 全自动：手机 退出登录 → QQ登录 → 同意 → 抓包 → 出票 → 换 token
python3 auto_ticket.py --adb-relogin --flows /tmp/lpx4/mitm6.flows --account qq --direct

# C) 换账号：到 QQ 授权页后等 30s（手动点「切换账号」）
python3 auto_ticket.py --adb-relogin --wait-approve 30 --flows /tmp/lpx4/mitm6.flows --account other --direct
```

- `auto_ticket.py` 用 `_latest_flow.py`（需要装有 mitmproxy 的解释器，默认 `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`，可用 `MITM_PYTHON` 改）读 flows；随后用 JSON-AES key/iv 解出明文并校验签名。
- adb 驱动：自动处理「该账号已在其他手机登录」弹窗（点「我知道了」）、`MainActivity → 我的 → iv_title 设置 → 滚到底 退出登录 → 确定`、`BeforeLoginActivity/LoginHomeActivity → QQ登录 → 同意 → 回主界面`。
- 直连换 token 遇到限频「请稍后重试!」会自动退避重试（15s/30s/45s）；实测 App 刚登录完立刻调会被限频，等 ~20–25s 再调即可成功。
- 实测（2026-12-23 02:08–02:09）：`--adb-relogin` 自动完成退出→QQ授权（nonce 643220，sign_match=True）→出票 706 字符→等 25s 后 `--direct` status 1 → `LEPAO_ACCOUNT=qq apk_client.py --local form User/User` status 1；手机 curl 访问新二维码链接 → 「✅ 登录成功（QQ授权）」。

## 9. 关于「二维码一直不变 / 自动刷新」

- 二维码内容 = `http://<HOST>:<PORT>/t/<ticket>`，ticket 固定 → 图片不变；变的是它里面 QQ accesstoken 的有效期（~15 分钟）。
- 想要新码：重新授权一次（`auto_ticket.py --adb-relogin …`）即可，一条命令出票 + 出二维码。
- ~~无法做成「每分钟自动换票」：服务端要求 nonce/lpm7 与 QQ 授权请求一致，不能自行伪造新票。~~ **已证伪（2026-12-23 15:32 实测）**：删掉 `lpm7`、改掉 `nonce` 均仍 status 1；之前的失败全是同一账号 ~30s 一次的限频。详见 [`docs/09-remote-authorize.md`](09-remote-authorize.md)。

## 10. 登录态分享与续期（`--refresh`）

把**自己的**账号交给别人/另一台设备用，不需要「抓号器」——登录态就是账号文件里的几个字段：

| 字段 | 含义 |
|---|---|
| `uid` | 用户 ID（殇. = 22136346） |
| `token` | access_token（32 位 hex），所有接口的 `token` 参数 |
| `refresh` | refresh_token，续期用 |
| `refresh_expire` | refresh_token 过期时间（Unix 秒，约 31 天后） |
| `mobileDeviceId` | 会话绑定的设备 ID，**必须一起带走**（不绑 IP） |

- 分享：把 `~/.lepao/accounts/qq.json`（或 `~/.lepao/token.json`）整个复制到对方机器的同一路径 → `python3 apk_client.py --local form User/User` 直接可用。对方不需要装 App、不需要手机号验证码、不需要 QQ。
- 续期：`python3 apk_client.py --local --refresh [ACCOUNT]` → `POST /v3/api.php/Login/RefreshToken`（JSON 协议），请求字段 `access_token / refresh_token / token(=access_token) / uid` + 公共参数；返回新的 `access_token / refresh_token / refresh_expire` 并写回账号文件（`LEPAO_ACCOUNT=qq` 时写 `~/.lepao/accounts/qq.json`）。
- 实测 2026-12-23 02:16：`LEPAO_ACCOUNT=qq python3 apk_client.py --local --refresh` → status 1，返回新 `access_token`（EAC86A79AE1C29B6B79291AA08B7B44B…）新 `refresh_expire`=1800641796；随后 `LEPAO_ACCOUNT=qq python3 apk_client.py --local form User/User` → status 1（name 殇.）。
- 互踢：同一账号新的**登录**（quickLoginV339 / loginAdmin 等）会把旧会话顶下线（旧 token 调接口返回 `102 该账号已在其他手机登录，您已被下线！`，手机 App 弹「我知道了」）。所以把 token 分享出去后，原设备（手机 App）可能被踢；要用就统一用分享的 token/refresh。
- 手机号登录：App 的 `type=1` 手机号+短信验证码登录本仓库未抓包；当前账号是 QQ 授权登录（User/User `type=2`、`phone=""`），分享登录态不依赖手机号。
- 注意：`~/.lepao/token.json` 是默认账号文件；02:16 实测它已是旧会话（status 102），最新可用的是 `~/.lepao/accounts/qq.json`。
