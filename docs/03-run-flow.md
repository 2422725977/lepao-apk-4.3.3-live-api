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

## 四、当前卡点

| 步骤 | 状态 | 原因 |
|---|---|---|
| 2 `beforeRunV260` | 请求发不出去 | 请求体 `key=` 密文算法未知（01 §5）；只能用 App 自己发、我们读响应 |
| 4 `getTimestampV278` | 未通 | 明文可发但返回「认证信息不全」，缺业务参数键（需抓 App 开跑流程） |
| 6 `getOssSts` | 请求发不出去 | 同 `key=` 密文 |
| 8 `stopRunV278` | 未测 | 需要 2/4/6 的句柄与 OSS 上传结果；且带 `flag` 头 |

**下一步**（任一即可打通）：
1. 解出 `key=` 密文（见 05 的尝试与建议方向）；
2. 或在手机上点「开始乐跑」，用 mitm 抓下 2→4→8 的**响应**与明文参数键名（请求体是密文，但响应可解），确认 `getTimestampV278`/`setRunZone`/`stopRunV278` 需要哪些键；
3. 或换思路：找第三方已复刻 4.3.3 的实现对照 `key=` 算法。
