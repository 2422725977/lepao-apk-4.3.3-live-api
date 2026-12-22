# 扫码登录电脑后台（lerun.lptiyu.com）—— 链路已打通，卡在「不是管理员」

> 实测 2026-12-23 00:44–00:58。结论先行：
> 1. 步道乐跑 4.3.3 的「二维码登录」**不是**微信/QQ 授权登录 App 账号，而是**扫码登录电脑管理后台** `https://lerun.lptiyu.com`（App 内 `QrLoginActivity` 标题就是「扫码登录电脑后台」）。
> 2. 整条链路（起票 → 确认 → 轮询拿后台会话）已完整复现，**确认这一步本机客户端自己就能做，不必用手机扫**。
> 3. 用当前账号 `殇.`（uid 22136346，学校未认证）实测：`loginAdmin` 返回 `status=1` 绑定成功，但 `checkCode` 返回 `{"code":0,"msg":"你不是管理员"}` —— 后台只放行**学校管理员**账号。

## 一、三步链路

| 步骤 | 谁发 | 请求 | 实测响应 |
|---|---|---|---|
| ① 起票 | 电脑（浏览器 JS / 本脚本） | `GET /setting.php/index/login.html` 拿 cookie → `POST /setting.php/index/createCode` | `{"code":1,"data":"<32位hex>"}`，**二维码内容就是这串 hex** |
| ② 确认（手机扫码） | 已登录的 App | `POST https://api2.lptiyu.com/v3/api.php/SchoolAdmin/loginAdmin`（旧协议明文 form，额外字段 `ticket=<code>`） | 本机客户端：`{"status":1,"info":"","data":null}`；App 自己扫：`{"status":101,"info":"登录信息失效，请重新登录"}`（见 §三） |
| ③ 轮询 | 电脑 | `POST /setting.php/index/checkCode` `{code, schoolID}` | `code=4` 等待扫码 → `code=0 {"msg":"你不是管理员"}`（管理员账号应为 `code=1` 并 `Set-Cookie` 后台会话） |

`checkCode` 返回码：`4` 等待扫码 / `1` 成功（Set-Cookie 即后台会话）/ `2` 过期（重新起票）/ `3` 多所学校管理员（选 schoolID 后重轮询）/ `5` 提示并刷新 / `0` 一般错误（如「你不是管理员」）。

## 二、手机端界面与抓到的确认请求

- 「我的 → 我的二维码」页面（`/v3/api.php/UserAccount/getQRCodeInfo`）：二维码内容是 `qrcode_info`（base64 32 字节），**不是**后台扫码用的票。
- 扫码入口是 `QrLoginActivity`（未导出，root 下 `am start -n com.lptiyu.tanke/.activities.QrLoginActivity` 可直接打开）：
  - 文案：「登录电脑后台可以进行更多高级管理」/「在电脑浏览器打开下面网址:」`https://lerun.lptiyu.com`（`tv_admin_url`）+「复制网址」/「使用本界面右上角扫一扫进行登录」。
  - 右上角扫码 → `ScanCabinetQRCodeActivity`（标题「扫码登录」），右上「相册」→ Matisse 选图（所以可以把起票二维码 PNG 推给手机用相册喂给它）。
- 扫到内容后 App 发出的就是第 ② 步，抓包字段（旧协议 form，`sign=md5(sorted k+v 拼接 + SIGN_KEY)`，已验证与旧协议公式一致）：

```
version=233&version_name=4.3.3&mobileModel=LM-G820N&mobileDeviceId=6a85fd79-6475-40ba-95c3-9fa4b2dea10d
&mobileOsVersion=12&ostype=1&school_id=0&uid=<uid>&token=<token>&timestamp=<秒>&nonce=<6位>&ticket=<code>&sign=<md5>
```

## 三、为什么 App 自己扫是 101，本机调却是 1

- `SchoolAdmin/loginAdmin` 把 token 和 `mobileDeviceId` 绑定校验：App 扫码时带的设备号是 `6a85fd79-6475-40ba-95c3-9fa4b2dea10d`，用这个设备号调本机客户端 → `101 登录信息失效`；换回该 token 签发时的默认设备号 `ffffffff-b4be-5c57-ffff-ffffef05ac4a` → `status=1`。
- 所以「确认」完全可以用本机 `client/apk_client.py` 代劳：`qr_login.py --confirm`。

## 四、用法

```bash
# 起票 + 轮询（用手机 App 扫二维码 PNG）
python3 client/qr_login.py --out qr.png --poll

# 不用手机：本机直接调 SchoolAdmin/loginAdmin 绑定票再轮询（需 ~/.lepao/token.json 或 LEPAO_UID/LEPAO_TOKEN）
python3 client/qr_login.py --out qr.png --poll --confirm
# 实测输出：
#   二维码内容(code): 9b226ecd3c73a517da02a4f340a0070e
#   loginAdmin(确认) -> {"status": 1, "info": "", "is_encrypt": null, "data": null}
#   登录失败: {'code': 0, 'msg': '你不是管理员'}
```

## 五、边界 / 还没做到的

- **微信 / QQ 扫码授权登录乐跑账号本身**：服务端没有这种接口。App 的微信登录走微信开放平台 SDK（登录后把 `openid/unionid` 绑到乐跑账号，换 `access_token/refresh_token`），QQ 登录走 QQ SDK；网页端只有「电脑后台扫码登录」这一种二维码。
- 电脑后台只放行学校管理员（学校认证账号）；普通学生账号 `checkCode` 直接回「你不是管理员」，这不是客户端能绕的。
- 若后续拿到管理员账号：`--confirm` 后 `checkCode` 应返回 `code=1`，脚本会把 cookie 存到 `~/.lepao/admin_session.json`。
