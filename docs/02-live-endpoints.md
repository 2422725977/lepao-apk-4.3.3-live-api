# 02 实测接口清单（2026-12-22 真机抓包）

抓包文件里 `api2.lptiyu.com/v3/api.php/*` 共 10 个接口，全部已解密响应，脱敏副本见 [`data/live_capture.json`](../data/live_capture.json)。

| # | 接口 | 请求体 | 实测状态 | 响应要点 |
|---|---|---|---|---|
| 1 | `report/getOssSts` | `key=<密文>` | 1 | OSS STS：`SecurityToken`、`AccessKeyId`、`AccessKeySecret`、`Expiration`（2026-12-22T16:00:00Z）、`bucket=lptiyu-data`、`callback`（base64 的 JSON：callbackUrl=`https://api2.lptiyu.com/v3/api.php/WpIndex/ossCallback`） |
| 2 | `System/getIp` | 明文 + `type=2` | 1 | `{ip: "https://api2.lptiyu.com", is_hide_login: 0}` |
| 3 | `Login/RefreshToken` | `key=<密文>` | 1 | `{uid, access_token, refresh_token, refresh_expire}`（轮换 token，见 04） |
| 4 | `Advertise/getAllSchoolAdvertise` | 明文 | 1 | `[]`（本账号未认证学校） |
| 5 | `Discover/getUnreadMessageNumV330` | 明文 | 1 | `{is_red: 0}` |
| 6 | `Message/unreadMessageNumV220` | 明文 | 1 | `{unreadDiscoverNum: 0, unreadMessageNum: "0", wp_notice: 0}` |
| 7 | `Run2/beforeRunV260` | `key=<密文>` | 1 | 开跑前规则/配置（见 03 §1） |
| 8 | `system/update` | 明文 | 1 | `{max_version: "233", min_version: "230", versionCode: "230", versionNumber: "4.3.3", url: "http://data.lptiyu.com/APK/budao_v4.3.3.apk", versionSize: "127"}` |
| 9 | `User/User` | 明文 | 1 | 个人资料（见下） |
| 10 | `Statuses/hotV300` | 明文 + `page=1&last_statuses_id=0` | 1 | 校园动态流：`banners[]`（积分兑换、运动手表等运营位）、动态列表（24 KB，已脱敏截断） |

## `User/User` 响应字段（脱敏）

```
name, phone(空), type "2", birthday, sex, high, weight, address,
num "0", finish_num "0", money "0", points "20", task_count "0",
signature, student_status "0", school_name "", role "0", student_num "",
run_record_num "0", img, level "0", experience "0", experiencelast "1",
teacherAuthority [], pointManage "0", appAdmin "0", appAdminV273 [],
schoolAppAdmin [], bootImg, bootLogo,
user_rank {rank "1", rank_name "乐跑小萌新1星", rank_icon https://data.lptiyu.com/...}
```
本账号 `student_status=0`、`school_name=""` → 未做学校认证，属于「自由跑」状态。

## 明文可调（手机 curl 实测）

| 接口 | 结果 | 备注 |
|---|---|---|
| `User/User` | status 1 | 正常 |
| `Message/unreadMessageNumV220` | status 1 | 正常 |
| `Run/getTimestampV278` | status 100 `认证信息不全` | 接受明文参数，缺业务参数（如 game_id/term_id 类，键名待抓开跑流程确认） |
| `Run2/allRecordList` | status 100 `好像出了点问题，请稍后重试~` | 接受明文，缺分页/学期参数 |
| `Run/getRank` | 有响应（gzip） | 接受明文，需 `--compressed` |
| `WpLogin/getSchoolInfo` | status 0 `参数错误` | 接受明文，缺参数 |
| `UserAccount/getQRCodeInfo` | status 1 | `{uid, auth_status:0, student_num, name, nickname, avatar, qrcode_info: base64(32B)}` — 扫码登录用的二维码 token |
| `Run2/beforeRunV260` | 明文 → `非法请求`；**新协议 `key=` → status 1** | 必须走 JSON-AES 新协议（见 05） |
| `report/getOssSts` | 明文 → `非法请求`；**新协议 `key=` → status 1** | 同上 |
| `WpIndex/getOssSts` | status 1 | 旧协议可用，返回 STS 三件套（与 `report/getOssSts` 同构） |
| `Run/setRunZone` / `Run/stopRunV278` / `Run/recordDetailV270` / `Run/runScore` / `Run/getTimestampV278` | 旧协议可达，缺业务参数 | 见 03 §四 探测表 |

## 静态清单

`data/endpoints.csv` 是从 4.3.1 样本字符串表恢复的完整接口表（约 300+ 条，含跑步面 34 条），与 4.3.3 真机抓到的接口名一致（`Run2/beforeRunV260`、`report/getOssSts`、`Login/RefreshToken` 等都在）。

## 2026-12-23 新增：`key=` 新协议接口（可直调）

| 接口 | 协议 | 实测 |
|---|---|---|
| `Run2/beforeRunV260` | 新协议 JSON-AES（`key=`） | status 1，data 解密后 1981 字符 JSON |
| `report/getOssSts` | 新协议 JSON-AES（`key=`） | status 1，STS 三件套 |
| `Login/RefreshToken` | 新协议 JSON-AES（`key=`） | App 抓包正常调用（轮换 token） |
| `WpIndex/getOssSts` | 旧协议 form | status 1，STS 三件套 |

空参探测结果与更多接口见 [`data/probe_results.json`](../data/probe_results.json)、[03](03-run-flow.md) §四。
