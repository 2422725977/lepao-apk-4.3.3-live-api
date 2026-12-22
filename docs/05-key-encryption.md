# 05 `key=` 密文：已知与已排除

## 观察
- 3 个接口请求体仅 `key=<urlencode(base64(密文))>`，base64 带 `%0A` 换行（PHP chunk_split 风格）。
- 解码长度：`Login/RefreshToken` 544 B；`Run2/beforeRunV260` 448 B；`report/getOssSts` 448 B —— 都是 16 的倍数，像是 16 字节分组密码 + padding。
- 这三个接口发明文参数 → `{"status":0,"info":"非法请求"}`；带 sign 也一样。
- 响应 data 与其它接口一样是 AES-128-CBC(AES_KEY/AES_IV)。

## 已排除（均无合法 PKCS7 padding / 无 JSON 头）
- 模式：CBC、ECB、CFB、OFB、CTR
- 密钥：`AES_KEY`、`AES_IV`、两者互换/拼接(K+IV、IV+K、K+K、IV+IV)、`md5/sha1/sha256(SIGN_KEY|AES_KEY|AES_IV)`、`APP_KEY`(MMKV，35 B 非 16/32)、十六进制形式的 key
- IV：`AES_IV`、`AES_KEY`、全零、密文前 16 B / 后 16 B、md5(SIGN_KEY) 等

## 环境事实
- APK 4.3.3（/tmp/lp433.apk，133 MB）为 kiwivm/爱加密壳：`classes.dex` 58 MB，字符串池明文可读（`AES/CBC/PKCS5Padding`、`beforeRunV260`、`getOssSts`、`AES128Encode` 等），但 jadx 只还原 3 个壳类（StubApplication/Xkd/AR）。
- Frida attach 会被风控杀进程（`UniverseSecNo2 [hit] No5` → signal 9）。
- 内存转储：`/proc/<pid>/maps` 中未找到明文业务 dex（`Lcom/lptiyu` 仅出现在 dalvik 主空间少量字符串里）；`base.vdex` 是加密 dex 的原样拷贝。
- `/data/data/com.lptiyu.tanke/files/.jiagu/mini.dex` 只有 292 B 壳桩。

## 建议方向
1. 手机上点「开始乐跑」抓 2→4→8 的响应与明文参数键（请求密文解不了，但响应可解），先补全接口参数表；
2. 从 native 层（爱加密/kiwivm so 或 JIT 后的内存）找 `key=` 的构造点；
3. 对照第三方已复刻 4.3.3 的实现（旧仓库 docs/04 提到「第三方 4.3.3 复刻用 report/getOssSts + policy + HMAC-SHA1」）。
