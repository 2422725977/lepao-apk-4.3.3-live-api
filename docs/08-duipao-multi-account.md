# 08 · 代跑多客户账号管理（每个客户各自的登录态）

> 前提：账号是**客户本人的**，登录态来自客户本人在 App 里的授权（QQ 登录 → 同意）。本仓库不包含任何窃取他人凭证的功能。

## 1. 一个客户 = 一个账号文件

| 文件 | 内容 |
|---|---|
| `~/.lepao/accounts/<客户名>.json` | `uid` `token` `refresh` `refresh_expire` `mobileDeviceId` `name` `source` … |
| `~/.lepao/tickets/<客户名>` | 该客户的登录票据（zlib+base64url） |
| `~/.lepao/captures/<客户名>_<时间>.json` | 该客户授权那次 `quickLoginV339` 的明文（含 QQ accesstoken，等同凭证，勿外传） |

## 2. 收一个新客户（客户本人在你手机上点一次同意）

```bash
cd client
python3 auto_ticket.py --adb-relogin --wait-approve 30 --flows /tmp/lpx4/mitm6.flows --account client1 --direct
```

脚本流程：手机 App 退出登录 → QQ 登录 → 停在 QQ 授权页 30 秒（这段时间点「切换账号」登录**客户的 QQ**，或客户自己点）→ 自动点同意 → 抓 `quickLoginV339` → 解密校验签名 → 存票据 → `--direct` 换 token → 写 `~/.lepao/accounts/client1.json`。

- 下一个客户：把 `--account` 换成 `client2` 再跑一次即可（会重新走一遍 退出→QQ登录→切换账号）。
- App 登录页只有「微信登录 / QQ登录」两个入口，没有手机号验证码入口；微信登录目前失败（服务端 type=3 分支要求微信 openid/accesstoken），所以走 QQ。
- 手机同一时刻只登录一个账号；收完客户 A 的 token 后切回自己的账号不影响 A 的 token（不同账号各自会话）。

## 3. 日常使用

```bash
python3 accounts.py list                 # 所有客户：uid 昵称 token 尾号 refresh 到期时间
python3 accounts.py check qq client1     # 逐个调 User/User 看登录态是否有效
python3 accounts.py refresh              # 全部续期（Login/RefreshToken，写回各自文件）
python3 accounts.py refresh client1      # 只续期某个客户

LEPAO_ACCOUNT=client1 python3 apk_client.py --local form User/User
LEPAO_ACCOUNT=client1 python3 apk_client.py --local json Run2/beforeRunV260
```

- `refresh_token` 约 31 天有效，每次 `--refresh` 会拿到新的 refresh_token 并把到期时间顺延；只要每 30 天内续一次，客户就不用重新授权。
- 实测 2026-12-23 02:22：`accounts.py list` → qq（殇.，refresh 到期 30天23小时后）；`accounts.py check qq` → ✅ status=1。
