# 05 `key=` 密文：已解出（AES-128-CBC 静态 key/iv + salt 签名）

> 结论先行：`key=` 就是 `base64( AES-128-CBC-PKCS5( JSON(params) ) )`，key/iv 是 App 进程内存里的两段 16 字符常量（**不是**小程序那组 `AES_KEY/AES_IV`）；`sign` 是 `md5(SALT + 排序拼接)`，SALT 是另一段 16 字符常量。2026-12-23 已在真机 + 服务端双向验证。

## 1. 怎么拿到的：冻结进程 + `/proc/<pid>/mem` 转储

手机已 root（Magisk），App 4.3.3 是 kiwivm/爱加密壳，jadx 只能还原 3 个壳类，Frida attach 会被风控杀进程（`UniverseSecNo2 [hit] No5` → signal 9），所以改走**内存快照**：

1. 手机走 mitmdump 代理，强制停止后重启 App，登录态恢复；
2. 轮询 mitm 日志，出现 `Run2/beforeRunV260` 时立刻 `su -c 'kill -STOP <pid>'` 冻结进程；
3. `su -c 'dd if=/proc/<pid>/mem skip=314572800 count=1073741824 bs=1' | gzip > snap.gz`（只转储主空间，约 8 MB gz）；
4. 解压后扫描：
   - 明文 JSON：`{"lpm7":"…","mobileDeviceId":"…","mobileModel":"LM-G820N","mobileOsVersion":"12","nonce":"105001","ostype":"1","school_id":"0","timestamp":"1797956305","token":"…","uid":"…","version":"233","version_name":"4.3.3","sign":"96b647d9…"}`（Android `org.json` 风格：斜杠写作 `\/`，`lpm7` 内是带 `\n` 的 b64）；
   - JSON 前后几 KB 内就是 `AES/CBC/PKCS5Padding`、`aes-128-cbc` 字符串，以及两段 16 字节常量（AES key、AES iv）和一段 16 字符的 salt；
   - 紧跟 salt 的是一条约 288 字符的签名拼接串（见 §3）。

## 2. 请求格式

```
POST https://api2.lptiyu.com/v3/api.php/<Module>/<action>
Content-Type: application/x-www-form-urlencoded;charset=UTF-8
User-Agent: Dalvik/2.1.0 (Linux; U; Android 12; LM-G820N Build/SKQ1.211103.001)

key=<urlencode(base64( AES-128-CBC-PKCS5( json.dumps(params, sort_keys=True, separators=(',',':')) ) ))>
```

| 项 | 值 |
|---|---|
| 算法 | AES-128-CBC / PKCS5Padding（PKCS7） |
| key | `goMEzJ1pDpncNHb9`（16 字节，内存常量） |
| iv | `ZUrAS2lUidjyY2gK`（16 字节，内存常量） |
| 编码 | base64（PHP `chunk_split` 风格可带换行，`urlencode` 后换行变 `%0A`） |
| JSON | 键按字典序；`ensure_ascii` 无关紧要（Android 端把 `/` 转义成 `\/`，服务端两种都收） |

明文参数（`params`）字段：

| 键 | 示例 | 说明 |
|---|---|---|
| `version` / `version_name` | `233` / `4.3.3` | |
| `mobileModel` | `LM-G820N` | |
| `mobileDeviceId` | `ffffffff-b4be-5c57-ffff-ffffef05ac4a` | 设备 UUID；**不参与 sign** |
| `mobileOsVersion` | `12` | |
| `ostype` | `1` | |
| `school_id` | `0` | 未认证学校=0 |
| `uid` / `token` | | 当前账号（token 每次 RefreshToken 轮换） |
| `timestamp` | `1797956305` | 10 位秒 |
| `nonce` | `105001` | 6 位随机数字 |
| `lpm7` | `<约 108 字符 b64，解 80 字节>` | App 生成的会话/风控串；**实测可省略**（省略也能成功） |
| `sign` | 32 hex md5 | 见 §3 |
| 业务字段 | 如 `access_token`、`refresh_token`（RefreshToken 接口） | 按接口追加 |

## 3. sign 算法（实测逐条复算命中）

```
concat = "".join(f"{k}{v}" for k, v in sorted(params.items())
                 if k not in ("mobileDeviceId", "sign"))
sign   = md5( SALT + concat ).hexdigest()
```

- `SALT = eFoqdHOdDy6ViJ0i`（16 字符常量，App 内存 interned 字符串表里也有）。
- 内存里的原串：`eFoqdHOdDy6ViJ0ilpm7W9pa…OxA=\nmobileModelLM-G820NmobileOsVersion12nonce105001ostype1school_id0timestamp1797956305token…uid22136346version233version_name4.3.3` → md5 正是 JSON 里的 `sign`。
- **`mobileDeviceId` 在 JSON 里但不参与签名**：把它拼进去 → `{"status":0,"info":"非法请求"}`。

## 4. 服务端验证结果

| 调用 | 结果 |
|---|---|
| `Run2/beforeRunV260`（salt+不含 mobileDeviceId 的 sign，带 lpm7） | 成功，`data` 解出 1981 字符 JSON（`authStatus=0`、自由跑配置…） |
| 同上但 sign 含 `mobileDeviceId` | `{"status":0,"info":"非法请求"}` |
| 同上但省略 `lpm7` | 同样成功 |
| `report/getOssSts`（新协议） | 成功，返回 OSS STS 三件套 |
| 用该协议打旧协议接口（如 `User/User`） | `{"status":0,"info":"参数错误"}` —— 接口不认新协议 |
| 用旧 form 协议打新协议接口（如 `Run2/beforeRunV260`） | `{"status":0,"info":"非法请求"}` |

## 5. 哪些接口走新协议

| 新协议 `key=`（JSON-AES） | 旧协议 明文 form（md5(concat+SIGN_KEY)） |
|---|---|
| `Login/RefreshToken` | `System/getIp`、`User/User`、`Run/getTimestampV278`、`Run/setRunZone`、`Run/recordDetailV270`、`Run/runScore`、`Run/getTotalRank`、`Run2/allRecordList`、`WpIndex/getOssSts`、`Report/getOssSign`、`Run2/getStudentVenaPoint` … |
| `Run2/beforeRunV260` | |
| `report/getOssSts` | |

> 两套协议共用同一套外层字段与响应加密（响应 `data` 仍是小程序那组 `AES_KEY/AES_IV` 的 base64 AES-128-CBC/PKCS7）。

## 6. 复现脚本

见 [`client/apk_client.py`](../client/apk_client.py)（`--local json <path>` / `--local form <path>`）。关键片段：

```python
SALT = "eFoqdHOdDy6ViJ0i"
concat = "".join(f"{k}{p[k]}" for k in sorted(p) if k not in ("mobileDeviceId", "sign"))
p["sign"] = hashlib.md5((SALT + concat).encode()).hexdigest()
js = json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
ct = AES.new(KEY, AES.MODE_CBC, IV).encrypt(pad(js, 16))
body = "key=" + urllib.parse.quote(base64.b64encode(ct).decode(), safe="")
```

## 7. 排除过的方向（供后来者少走弯路）

- 用 `AES_KEY/AES_IV`、`SIGN_KEY` 派生、`APP_KEY`(MMKV) 去解 `key=` → 全部无合法 padding；
- 在 mitm 抓包里找 `key=` 原文重放 → 旧 timestamp/nonce → `非法请求`；
- 静态反编译（jadx/jadx 4.3.3）→ 壳类只有 3 个，业务代码不在 dex。
