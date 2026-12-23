# 10 · QQ 网页 OAuth：远程拿任意 QQ 的乐跑 token（不需要手机在手上）

> 目标：客户不在身边、机器上没有乐跑 App，也能让**客户用自己的 QQ** 完成授权，我们在 Mac 上换出
> 该账号的乐跑 `uid/token`，直接代跑。结论先说：**可行**，靠的是 QQ 互联「移动应用隐式授权」网页。

## 1 协议事实（静态 + 实测）

| 项 | 值 | 来源 |
|---|---|---|
| QQ appid | `1105660458` | `classes.dex` 里唯一 10 位 `110xxxxxxx` 字符串 |
| 授权端点 | `https://graph.qq.com/oauth2.0/m_authorize?response_type=token` | dex 字符串常量，紧跟 `&display=mobile&scope=` / `&redirect_uri=` |
| redirect_uri | `auth://tauth.qq.com/` | dex 字符串 + 服务端 501 反证（自定义回调一律拒绝） |
| openid 端点 | `https://graph.qq.com/oauth2.0/me?access_token=…` | dex 字符串 |
| 回调形态 | `auth://tauth.qq.com/#access_token=…&expires_in=…&openid=…` | Playwright `Page.frameRequestedNavigation` 实测 |
| 桌面授权页 | `oauth2.0/authorize`（display=pc） | **HTTP 302 → 100008「该网站尚未开通QQ帐号登录」**：移动 appid 不能走 PC 页 |

实测两条：

```bash
# 移动页：200，直接是「QQ 授权登录」表单（QQ号/邮箱/手机号 + 密码 + 授权说明「步道乐跑将获得…」）
curl -s -A "<iPhone UA>" "https://graph.qq.com/oauth2.0/m_authorize?response_type=token\
&client_id=1105660458&display=mobile&scope=get_user_info&redirect_uri=auth%3A%2F%2Ftauth.qq.com%2F"

# 换成自己的 https 回调：501（回调必须备案，只能用 auth://tauth.qq.com/）
```

> 注意：手机/模拟器 WebView 里如果全局 `http_proxy` 还指着旧的 mitm（`settings get global http_proxy`
> 返回 `192.168.2.1:8888`），页面会白屏；`settings put global http_proxy :0` 后立刻正常。这不是加固。

## 2 两条落地路径

### A. 客户自助链接（推荐；**客户自己授权，代跑的人不碰密码**）

每个客户一条独立链接、独立浏览器上下文（cookie 隔离，不会串号）：

```bash
cd tools/relay && node relay.mjs --port 8899 --public http://<内网或公网地址>:8899
# 打开 http://<...>:8899/ → 填客户名 → 得到 /s/<id> → 发给客户
# 客户在自己手机/电脑上：输 QQ 号 → 密码（或扫码）→ 同意授权 → 页面显示 ✅
# 结果：~/.lepao/accounts/<客户名>.json（uid/token 已就绪，直接代跑）
```

### A2. 单人调试版（自己测链路用）

`tools/relay/relay.mjs`：headless Chrome 打开上面的移动授权页 → 把画面以 jpeg 推到客户浏览器 →
客户的点击/输入经 `/tap` `/key` `/text` 转发回 Chrome（`Input.insertText`）→ 授权成功那一下，
CDP 的 `Page.frameRequestedNavigation` 给出带 fragment 的 `auth://tauth.qq.com/#access_token=…` →
服务端解析 token、取 openid、调 `client/qq_web_login.py` 换乐跑 token。

```bash
cd tools/relay && node relay.mjs --port 8899 --account 客户A --nick 张三
# 客户浏览器打开 http://<你的内网/Tailscale IP>:8899
# 输入 QQ 号 → 回车 → 输入密码 → 回车 → 点「登录」→（可能弹短信验证，照页走）
# 页面底部出现 {"ok":true,...} 即成功，token 落在 ~/.lepao/accounts/客户A.json
```

### B. 客户手机装一个 12 KB 的「接收器」

`tools/qq-catcher/`（自建，无第三方依赖）：声明 `auth://tauth.qq.com` 的 intent-filter，
客户点开授权页、在 QQ 里同意后，回跳的 token 直接落到这个 App 里显示 + 复制 + 上报。

```bash
cd tools/qq-catcher && ./build.sh          # aapt2 → d8 → zipalign → apksigner
adb install -r dist/qq-catcher.apk          # 客户端：直接发 apk 给他装
```

`CatchActivity.REPORT` 默认 `http://[HOST]:[PORT]/cb`，填你自己的地址就会自动上报；不填只显示/复制。

## 3 换 token

```bash
python3 client/qq_web_login.py --access-token <AT> --openid <OPENID> --account 客户A --nick 张三
# 请求：Login/quickLoginV339  type=2(QQ)  accesstoken/openid/lpm7 均按 App 习惯尾随 "\n"
# 成功：{"ok":true,"account":"客户A","uid":"...","token":"xxxx…","file":"~/.lepao/accounts/客户A.json"}
```

## 4 限制与坑

- **限频 30 s**：同一 nonce 连续调 `quickLoginV339` 会 `请稍后重试!`（docs/09 实测），换账号时错开。
- **短信验证**：QQ 首次在新环境网页登录常触发，客户自己收短信即可，我们碰不到也不需要。
- **token 有效期**：QQ `access_token` 约 30 天；乐跑 token 走 `Login/RefreshToken` 续期（accounts.py refresh）。
- **`lpm7`**：110 字符设备指纹 base64，脚本默认复用真机捕获值；是否必填未单变量验证过，报错就先试 `--no-lpm7`。
- **type**：`1` 手机号分支（会报「手机号不能为空!」）、`2` QQ（本流程）、`3` 微信（要微信 openid）。
- 桌面浏览器直接开 `oauth2.0/authorize` 必 100008；只有 `m_authorize`（移动页）能出表单。
