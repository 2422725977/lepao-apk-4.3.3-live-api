# 03 跑步链路：实测到哪一步、卡在哪

## 一、`Run2/beforeRunV260` 实测响应（`key=` 密文请求，响应可解）

本账号未认证学校 → 返回「自由跑」配置（`school_id=0`、`run_zone_name=自由跑`、`authStatus=0`）：

| 字段 | 实测值 | 含义 |
|---|---|---|
| `authStatus` | 0 | 未认证学校；`tips`="认证学校信息，开启校园阳光跑步，点我去认证" |
| `school_id` / `school_name` | 0 / 乐跑 | 学校 |
| `run_zone_name` | 自由跑 | 跑区（无定向越野打卡点） |
| `total_num` / `total_distance` | 0 / 0 | 学期累计 |
| `run_tips` | 5 条 | 安全须知，含「防作弊系统检测…模拟器和代步…取消成绩」 |
| `android_gps_level` | 0 | Android GPS 档位 |
| `android_gps_max_distance` | 30 | 最大定位漂移（米） |
| `android_gps_start_precision` | 30 | 起跑定位精度要求（米） |
| `android_gps_process_precision` | 100 | 途中精度要求 |
| `android_gps_log_precision` | 100 | 记录点精度阈值 |
| `stepLength` | 0.5 | 步长（米） |
| `cache_time` | 600 | 缓存秒数 |
| `weekData` | 周一~周日 distance "0" | 本周数据 |
| `user_rank_name` | 乐跑小萌新1星 | 称号 |
| `running_standards_h5` | https://api2.lptiyu.com/bdlp_h5_fitness_test/view/rule/index.html | 标准说明 H5 |
| `auth_num` / `school_auth_num` | 45160941 / 0 | 认证相关编号 |
| `android_cheats` / `run_face_verify_config` | [] / {} | 作弊名单、人脸验证配置（空） |
| `need_network` | 1 | |
| `gaode_map_type` | 2 | 高德地图图层 |
| `is_location_white_list` | 0 | 定位白名单 |
| `gyp_banner` / `gyp_url` / `cover` / `ruleUrl` / `run_check` | 空 | 运营位 |

完整脱敏响应：`data/live_capture.json` → `Run2/beforeRunV260.response.data`。

## 二、`report/getOssSts` 实测响应

```
SecurityToken / AccessKeyId / AccessKeySecret   （阿里云 STS 三件套，已脱敏）
Expiration  "2026-12-22T16:00:00Z"
bucket      "lptiyu-data"
callback    base64({"callbackUrl":"https://api2.lptiyu.com/v3/api.php/WpIndex/ossCallback",
                   "callbackBody":"bucket=${bucket}&object=${object}&etag=${etag}&size=${size}&mimeType=${mimeType}&imageInfo.height=...&imageInfo.width=...&imageInfo.format=...",
                   "callbackBodyType":"application/x-www-form-urlencoded"})
```

→ 轨迹文件走 OSS 直传（POST 表单带 policy/signature/callback），服务器在 `WpIndex/ossCallback` 收 OSS 回调。

## 三、跑步链路（按旧仓库文档 + 本次抓包）

```
1  WpLogin/getSchoolInfo          凭证校验
2  Run2/beforeRunV260             【key= 密文】拿规则/跑区/句柄        ← 实测响应已拿到
3  Run/setRunZone                 选跑区
4  Run/getTimestampV278           服务端时间锚点
5  本地生成轨迹 log_data / step_info / record_file
6  report/getOssSts               【key= 密文】OSS STS 三件套          ← 实测响应已拿到
7  OSS 直传轨迹密文
8  Run/stopRunV278  [flag 头]     提交（game_id=跑区id, distance, log_data, step_info, record_file…）
9  Run/recordDetailV270           权威成绩判定
```

## 四、2026-12-23 更新：`key=` 已解出，链路可直调

`key=` 密文 = AES-128-CBC(JSON)，key/iv/salt 均从 App 内存快照取得，详见 [05](05-key-encryption.md)。

| 步骤 | 状态 | 实测 |
|---|---|---|
| 2 `Run2/beforeRunV260` | ✅ 可直调（新协议 `key=`） | 返回 1981 字符 JSON（自由跑配置）；`lpm7` 可省 |
| 6 `report/getOssSts` | ✅ 可直调（新协议 `key=`） | 返回 STS 三件套 + `bucket=lptiyu-data` + `callback` |
| 6' `WpIndex/getOssSts` | ✅ 可直调（**旧协议 form**） | 同样返回 STS 三件套，`Expiration` 不同（另一张临时凭证） |
| 3 `Run/setRunZone` | 旧协议可达，缺参数 | 空参 → `跑区不存在`（需 `game_id`/`zone_id` 类字段，键名待抓开跑流程） |
| 4 `Run/getTimestampV278` | 旧协议可达 | 空参 → `status=100 认证信息不全`（可能要求已认证学校或业务参数） |
| 8 `Run/stopRunV278` | 旧协议可达 | 空参 → `非法请求`（缺业务字段/flag 头） |
| 9 `Run/recordDetailV270` | 旧协议可达 | 空参 → `记录id不能为空`（需要 `record_id`） |
| — `Run/runScore` | 旧协议可达 | `学生信息不存在或尚未通过认证`（本账号未认证学校） |

### 2026-12-23 接口探测（旧协议 form 空参，本机直连，已登录账号）

> 结果文件：[`data/probe_results.json`](../data/probe_results.json)。`404` = 4.3.1 字符串表里有、4.3.3 服务端已无此路由。

| 接口 | HTTP | status | info |
|---|---|---|---|
| `Run/setRunZone` | 200 | 0 | 跑区不存在 |
| `Run/stopRunV278` | 200 | 0 | 非法请求 |
| `Run/recordDetailV270` | 200 | 0 | 记录id不能为空 |
| `Run/runScore` | 200 | 0 | 学生信息不存在或尚未通过认证 |
| `Run/getTotalRank` | 200 | 0 | 参数错误 |
| `Run/setRunLocationRecord` | 200 | 0 | 非法请求 |
| `Run/stopFreeRunV220` | 200 | 100 | 好像出了点问题，请稍后重试~ |
| `Run/addRunComplain` / `Run/getDeepknowInfo` / `Run/getGeeInfo` | 200 | 0 | 参数错误 |
| `Run2/getStudentVenaPoint` / `Run2/getVenaPointInfo` | 200 | 100 | 好像出了点问题，请稍后重试~ |
| `Run2/checkUserDeviceV278` / `Run2/getDeviceCheckInfo` | 200 | 100 | 上传数据失败 |
| `Run2/getCaptureStatus` | 200 | 0 | 参数异常 |
| `Run2/gyroscope` | 200 | 0 | 非法请求 |
| `Report/getOssSign` | 200 | 0 | 非法请求 |
| `WpIndex/getOssSts` | 200 | 1 | ✅ STS 三件套（旧协议可用） |
| `Run/getTimestampV278` | 200 | 100 | 认证信息不全 |
| `Run2/allRecordList` | 200 | 100 | 好像出了点问题，请稍后重试~ |
| `User/myZone` | 200 | 100 | 被访问用户id不能为空 |
| `WpLogin/getSchoolInfo` | 200 | 0 | 参数错误 |
| `Run/getRank`、`Run/uploadRunRecord`、`Run2/checkSlipCode`、`WpIndex/ossCallback`(空 200)、`Running/applyFreeRun`、`Signin/getSinginListV278`、`Rule/newRunning`、`Run2/getTimestampV278` | 404 | — | 4.3.3 服务端无此路由 |

### 新协议（`key=`）已实测可用接口

| 接口 | 结果 |
|---|---|
| `Run2/beforeRunV260` | status 1，data 1981 字符 JSON |
| `report/getOssSts` | status 1，STS 三件套（`Expiration` 2026-12-22T17:00:00Z） |
| `Login/RefreshToken` | 抓包中 App 正常调用（轮换 token）；本仓库客户端可构造，但调用后旧 token 立即失效 |

### 仍待补的参数（需抓 App 开跑流程）

- `Run/setRunZone`：`zone_id` / `game_id` 键名
- `Run/stopRunV278`：完整业务体（见 03 §三 旧仓库文档的字段表）+ `flag` 头
- `Run/getTimestampV278` 的「认证信息不全」：可能要求 `school_id` 非 0 / 学校认证
- OSS 直传：`report/getOssSts` 的 `callback` 指向 `WpIndex/ossCallback`；轨迹上传后的 `record_file` 才可交给 `stopRunV278`

### 复现

```bash
export LEPAO_UID=... LEPAO_TOKEN=...            # 最新 token（~/.lepao/token.json 或环境变量）
python3 client/apk_client.py --local json Run2/beforeRunV260
python3 client/apk_client.py --local json report/getOssSts
python3 client/apk_client.py --local form WpIndex/getOssSts
python3 client/apk_client.py --local form Run/recordDetailV270 '{"record_id":"..."}'
```
