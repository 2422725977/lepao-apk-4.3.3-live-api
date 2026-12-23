# 09 · 远程授权（客户不在身边）

## 0. 先说结论（2026-12-23 15:31–15:32 实测）

| 测试 | 结果 |
|---|---|
| 原样明文调 `Login/quickLoginV339` | status 1（uid 22136346） |
| **删掉 `lpm7`** 再调 | status 1 ✅ |
| **改掉 `nonce`**（随机 6 位）再调 | status 1 ✅ |
| 连续快速调用 | `status 0 / 请稍后重试!`（**限频**，不是凭证问题） |

结论：

1. 出票只需要一对有效的 QQ `accesstoken + openid`（外加 openid 对应的 accesstoken 未过期）。
2. `lpm7`（App 生成的那串 110 字符）**不是必需**；`nonce` 也不需要与授权那次一致。
3. 之前判定的"nonce/lpm7 必须和授权请求一致、不能自行伪造新票"**是错的**，真实原因只是同一账号 ~30 秒一次的调用限频。
4. 所以「客户在自己设备上完成授权 → 我们拿 access_token/openid → 我们出票」这条路成立。

## 1. 方式 A：共享手机屏幕（推荐，今天就能用）

客户在自己电脑/手机上远程看到并操作我们这台手机，在 QQ 授权页自己点「同意」。

```bash
cd client
python3 remote_auth.py --account client1 --wait 120            # 起 scrcpy + 走授权，停 120s 给客户操作
python3 remote_auth.py --account client1 --wait 120 --tailscale # 异地：额外打印 Tailscale IP
```

`remote_auth.py` 做三件事：

1. 启动 `scrcpy`（手机屏幕串流，客户用任意远控软件看这块窗口；同网段用本机 LAN IP，异地用 Tailscale/ZeroTier IP）
2. 调 `auto_ticket.py --adb-relogin --wait-approve N`：App 退出登录 → QQ登录 → **停在 QQ 授权页 N 秒**
3. 客户点「同意」后自动抓 `quickLoginV339` → 出票 → 换 token → 写 `~/.lepao/accounts/client1.json`，并跑一次 `accounts.py check`

前置：手机 QQ 里要先登录客户的 QQ（见方式 B 的第 1 步；或让客户自己在串流里登录）。

## 2. 方式 B：短信验证码代登（不共享屏幕）

我们操作手机，客户只读他自己手机上的验证码：

1. 手机上打开 **QQ** → 登录页 → 选「**手机号登录**」→ 输入客户手机号
2. 客户把收到的 6 位验证码报给你 → 输入 → QQ 登录成功（若触发设备锁，按 QQ 提示让客户在安全中心确认）
3. 回乐跑 App：`python3 auto_ticket.py --adb-relogin --wait-approve 60 --flows /tmp/lpx4/mitm6.flows --account client1 --direct`
4. 授权页点「同意」→ 自动出票换 token → `accounts.py check client1`

- 这条不需要客户给 QQ 密码，也不需要共享屏幕；需要客户实时配合报码（60 秒内）。
- 同一手机同一时刻只能挂一个 QQ，所以客户排队收号。

## 3. 方式 C：纯网页 OAuth（客户只点一个链接）——当前不可行，卡在哪

要让客户在他自己的手机上点一个链接就完成授权，需要 **乐跑自己的 QQ 互联 appid + appkey**：

- 手机 QQ SDK 的授权是走 QQ App 的 msf/AIDL，access_token 由 QQ App 直接发给乐跑，**不需要 appkey**；
- 网页版 OAuth 要自己拿 `code` 去 `graph.qq.com/oauth2.0/token` 换 token，这一步**必须 appkey**，而且 `redirect_uri` 必须是该 appid 注册过的回调。
- 实测在 4.3.3 的 `classes.dex`（58MB）里搜不到明文 `110\d{8}`；manifest 被加固改过头（androguard 报 `header size does not equal 8`）。appid/appkey 是运行时由加固代码生成的。
- 要拿到它只能在**我们自己的手机**上 Frida hook 一次 QQ SDK（`com.tencent.tauth.*` / `com.tencent.open.*`）把 appid/appkey 打出来；拿到后才能做「托管授权页」。
- 微信同理：需要乐跑微信开放平台的 appid + appsecret，而且服务端 `type=3` 分支目前未打通（缺真实微信 openid/accesstoken），所以微信远程授权暂时是死的。

## 4. 限频规则（实测）

- 同一账号连续调 `Login/quickLoginV339`，约 30 秒一次；快于这个间隔返回 `status 0 / 请稍后重试!`。
- `auto_ticket.py --direct` 已内置 15/30/45s 退避重试；手工测试请自行间隔 35s。

## 5. 安全提醒

- 客户在自己设备上登录 QQ 后，**记得在 QQ 里退出**，别把客户 QQ 留在我们手机上。
- 账号文件（`~/.lepao/accounts/*.json`）就是账号本身，等同密码；`captures/*.json` 里含 QQ accesstoken，别外传。