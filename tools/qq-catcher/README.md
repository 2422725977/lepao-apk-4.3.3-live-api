# qq-catcher（12 KB 安卓小工具）

用途：让**客户自己的手机**完成「乐跑 QQ 授权」并把结果交给你，不需要他装乐跑。

原理：乐跑用的是 QQ 互联移动应用隐式授权（appid `1105660458`，回调 `auth://tauth.qq.com/`）。
本 App 声明同一个 scheme/host 的 intent-filter，QQ 同意授权后回跳的
`auth://tauth.qq.com/#access_token=…&openid=…` 就会落到这里 —— 直接显示 + 复制到剪贴板，
并把 `access_token/openid` POST 到 `CatchActivity.REPORT`（默认占位 `http://[HOST]:[PORT]/cb`）。

## 构建

```bash
./build.sh            # aapt2 → d8 → zipalign → apksigner，产物 dist/qq-catcher.apk
adb install -r dist/qq-catcher.apk
```

要求的本机环境：Android SDK（build-tools + 任一 platform）、JDK 11+；脚本自动挑最新 build-tools。

## 用法（客户端）

1. 装 apk，打开 → 顶部输入框已是授权 URL（可改）；
2. 点「打开授权页」→ 页面里点「授权并登录」；
3. 若跳进 QQ 就同意；若停在网页登录表单，直接输 QQ 号/密码（+短信验证）；
4. 成功回跳后本 App 显示 `access_token` / `openid` 并自动复制；有我方服务地址时自动上报。

拿到 token 后我方执行：

```bash
python3 client/qq_web_login.py --access-token <AT> --openid <OPENID> --account 客户A
```
