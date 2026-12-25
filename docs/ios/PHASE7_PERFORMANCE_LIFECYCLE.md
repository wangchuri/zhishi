# Phase 7：启动性能与生命周期（第一轮）

日期：2026-12-24
CI：[iOS Real Backend Server PoC #51612561196](https://github.com/wangchuri/zhishi/actions/runs/51612561196)（成功；真实 background/foreground + 模拟器内存警告 + WebContent 恢复）
前六轮：[#51592292005](https://github.com/wangchuri/zhishi/actions/runs/51592292005)、[#51596361740](https://github.com/wangchuri/zhishi/actions/runs/51596361740)、[#51600314147](https://github.com/wangchuri/zhishi/actions/runs/51600314147)、[#51603295323](https://github.com/wangchuri/zhishi/actions/runs/51603295323)、[#51606456561](https://github.com/wangchuri/zhishi/actions/runs/51606456561)、[#51609048004](https://github.com/wangchuri/zhishi/actions/runs/51609048004)
分支：`feat/ios-runtime-poc`，提交 `c091bca`

> 这是 Phase 7 的第一轮：加入计时、bytecode 预编译与生命周期 handler。
> **生命周期事件尚未在模拟器/真机上实际触发验证；内存、后台保活、WebView 内存未测量。**

## 1. 启动计时（新增）

- `ios_server.py` 的 `/health` 增加 `boot_ms`：
  - `env`：准备数据/config 的耗时；
  - `backend_import`：`from src.main import app` 的耗时；
  - `to_first_health`：从模块启动到第一次 `/health`。
- `PythonRuntime` 输出：
  - `Python initialized ... (+ms)`；
  - `Importing ios_server (+ms)`；
  - `start_in_thread returned (+ms)`。
- `AppDelegate` 输出：
  - `ZHISHI_POC_HEALTH_READY attempt=N elapsed_ms=...`；
  - `ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=...`。

### 实测（本轮，iPhone 16 Pro / iOS 18.5 模拟器，Debug）

```json
{"status":"ok","platform":"ios","python":"3.13.18","uptime_seconds":27.3,
 "routes":73,
 "boot_ms":{"env":3.3,"backend_import":19937.6,"to_first_health":22444.1}}
```

```text
Python initialized (+71 ms)
Importing ios_server (+73 ms)
start_in_thread returned (+21887 ms)
ZHISHI_POC_HEALTH_READY attempt=46 elapsed_ms=24421
ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=58975
```

观察：

- 主要耗时在 **backend import**（约 20s）；env 只占 3.3ms；uvicorn worker 启动/第一次健康约 1–2.5s。
- 首次真实前端在 WKWebView 内加载完成（`didFinish`）约 **59s**；从 backend ready 到
  page loaded 约 34s，明显比 health 更慢，需要单独拆分（首屏 JS/字体/接口/WebView 启动）。
- 与上一轮相比：`/health` uptime 34.8s → 27.3s；上一轮 `backend_import` 无单独计时
  （import probe 曾测 27.2s）。**不是严格 A/B 基准**（runner/缓存/模拟器状态不同），
  只能作为趋势参考。

## 2. 已尝试的优化：预编译 `.pyc`

CI 在构建前新增：

```bash
python3 -m compileall -q -f --invalidation-mode unchecked-hash ios/runtime-poc/fastapi_app
```

- 用相同 CPython 3.13 主机预编译 backend/frontend-server 源码为 `.pyc`；
- `unchecked-hash` 避免 Xcode 复制 bundle 后 mtime 变化导致 pyc 失效；
- 本轮 `backend_import` 19.9s（上一轮 import probe 27.2s），方向上更快，
  但需要固定环境做 A/B 基准后才能确认收益。
- 未预编译 Python 标准库；仍需评估（或使用 Python-Apple-support 自带优化）。

## 3. 生命周期处理（代码已加，事件未实测）

`AppDelegate.swift` 新增：

- `didEnterBackground`：记录 `ZHISHI_POC_LIFECYCLE background`；不假设后台永久运行；
- `willEnterForeground`：记录 `foreground`；仅在必要时重新健康检查/加载页面；
- `didReceiveMemoryWarning`：记录 `memory_warning`，不静默忽略；
- `webViewWebContentProcessDidTerminate`：记录 `webcontent_terminated`，
  重置页面状态并重新健康检查后重载 WKWebView；
- `PythonRuntime` 单例 + `started` 标记保证：重复进入前台/重载页面
  **不会再次初始化解释器或启动第二个服务器**；
- 健康检查等待保持 150s 上限。

**本轮 CI 只验证了代码编译与正常启动**；没有触发后台/前台/内存警告/WebView 终止事件，
因此这些处理路径尚未得到运行时证据。

## 3.1 第二轮实测：内存与 WebView timing（run 51596361740）

### 启动（同一轮；波动明显）

```json
{"uptime_seconds":36.4,"routes":73,
 "boot_ms":{"env":2.1,"backend_import":32103.5,"to_first_health":35555.5},
 "memory":{"maxrss":200433664,"unit":"bytes"}}
```

```text
Python initialized (+840 ms)
Importing ios_server (+845 ms)
start_in_thread returned (+35167 ms)
ZHISHI_POC_HEALTH_READY attempt=70 elapsed_ms=38698
ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=144015
ZHISHI_POC_WEBVIEW_TIMING {"dcl_ms":3224,"load_ms":3257,"resources":3,"transfer_bytes":4474617}
```

- 本轮 `backend_import` 32.1s（上一轮 19.9s），**预编译收益没有被稳定复现**；
  需要固定 runner/缓存/镜像做 A/B，不能宣称优化已生效。
- 页面自身很快：DCL 3.2s、load 3.3s、3 个资源、4.47MB；
  **真正慢的是 WebView 进程启动/调度**：health ready 38.7s → didFinish 144.0s 之间约 105s，
  而导航 timing 只有 3.2s。下一步需在 `webView.load`、`didStartProvisionalNavigation`
  与 `didFinish` 之间加时间点，确认是 WKWebView 进程启动还是页面资源等待。
- 本轮模拟器/运行时版本与前几轮不完全一致（`ps` 显示 iOS 18.6 模拟器 runtime），也增加了抖动。

### 内存（模拟器；单次采样）

| 采样 | 数值 |
|---|---|
| `/health` 首次（上传前）`ru_maxrss` | **200,433,664 bytes ≈ 191 MiB** |
| 上传 TXT+PDF 后 `/health` `ru_maxrss` | **219,197,440 bytes ≈ 209 MiB** |
| `ps` App 主进程 RSS | 220,384 KB ≈ 215 MiB |
| `ps` WebKit WebContent RSS | 179,104 KB ≈ 175 MiB |
| WebKit GPU / Networking RSS | 29,840 KB / 51,096 KB ≈ 29 / 50 MiB |

- App 主进程 + WebContent 约 390 MiB，加上 GPU/Networking 约 470 MiB；
  **已超过 Android 约 300MB 的参考目标**（iOS 没有这个硬限制，但需要作为优化基线）。
- 这是 `ps` RSS 单次采样，不是 Instruments/Memory Gauge 峰值；WebView 内存是独立内容进程；
  未测 PDF 解析/模型推理/后台峰值。`ru_maxrss` 包含已加载的 Python/原生 frameworks，
  上传后增加约 19MB（不能直接当作解析峰值）。
- 下一步：`os_proc_available_memory`/mach footprint、Instruments、上传/解析/推理分段峰值，
  以及减少 WebContent 预缓存（4.47MB / 3 资源中 PWA precache 的影响待核对）。

## 3.2 第三轮实测：定位 WebView 启动 gap + 实际触发 WebContent 恢复（run 51600314147）

### 启动与 WebView 分阶段打点

```json
{"uptime_seconds":29.3,"routes":73,
 "boot_ms":{"env":1.4,"backend_import":26017.3,"to_first_health":28848.9},
 "memory":{"maxrss":205332480,"unit":"bytes"}}
```

```text
WebView LOAD_REQUESTED   elapsed_ms=30688   (health ready 30681)
WebView DID_START        elapsed_ms=71860   ← 与 LOAD_REQUESTED 相差约 41.2s
WebView DID_COMMIT       elapsed_ms=72050
WebView LOADED           elapsed_ms=72971
WebView TIMING           {"dcl_ms":1970,"load_ms":1991,"resources":3,"transfer_bytes":4474617}
```

**结论：真正慢的是 WKWebView/WebContent 进程启动阶段（load 请求 → didStart 约 41s）；
从 didStart 到 didFinish 仅约 1.1s，页面自身 DCL 约 2.0s、3 个资源、4.47MB。**
下一步应评估在 Python 启动期间预热 WKWebView（load 一个本地 loading 页，避免提前触发
WebView loaded 状态），把 WebContent 启动与 backend import 重叠。

### 实际触发：WebContent 内容进程终止后的恢复 ✅

CI 在首屏加载后执行 `pkill -f 'com.apple.WebKit.WebContent'`（只杀 WebKit 内容进程，
App/Python 进程保留），实测日志：

```text
ZHISHI_POC_LIFECYCLE webcontent_terminated
ZHISHI_POC_WEBVIEW_DID_START elapsed_ms=80102
ZHISHI_POC_WEBVIEW_DID_COMMIT elapsed_ms=80162
ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=80714
WebView TIMING {"dcl_ms":564,"load_ms":594,"resources":3,"transfer_bytes":1453}
```

- delegate `webViewWebContentProcessDidTerminate` 被触发；App 没重启 Python；
- 重新健康检查后重载，二次 `WEBVIEW_LOADED` 成功；恢复用时约 **2.5s**（缓存命中）；
- CI 输出 `POC_LIFECYCLE_WEBVIEW_RECOVERY_OK`。
- 这验证了「WebView 内容进程被系统回收」分支；**background/foreground、内存警告仍未触发验证**。

### 内存（本轮单次采样）

- `/health` ru_maxrss：**205.3MB**；
- `ps`：App 主进程 ≈232MB；新 WebContent ≈207MB；Networking ≈53MB；GPU ≈51MB；
  App + WebContent ≈439MB，加辅助进程约 **543MB**。
- 内存比上一轮（约 470MB）更高，且 WebContent 是本轮重启后的新进程；仍需做分段峰值与
  WebView 内存优化，不能把单次采样当成稳定值。

## 3.3 第四轮实测：WKWebView 预热（run 51603295323）

### 改动

- App 启动时先用 `webView.loadHTMLString` 加载一个极小的空白页面，提前启动
  WebKit WebContent 进程（预热），与 Python backend import 重叠；
- 预热页不使用 `127.0.0.1` 主机，`didFinish` 用 host 判断，不触发真实页面
  `ZHISHI_POC_WEBVIEW_LOADED`/状态隐藏；
- 真实加载前仍设 `realPageRequested`，预热阶段的 didStart/didCommit 单独记录；
- 预热导航被真实 load 取消时的 `NSURLErrorCancelled` 不当作错误。

### 实测

```text
WebView PREWARM_START    elapsed_ms~?      （启动阶段）
WebView PREWARM_DID_START elapsed_ms=4203
WebView PREWARM_DONE      elapsed_ms=4280
WebView LOAD_REQUESTED    elapsed_ms=34492  (HEALTH_READY 26685)
WebView DID_START         elapsed_ms=42272  ← 与 LOAD_REQUESTED 相差约 7.8s（上轮 41.2s）
WebView DID_COMMIT        elapsed_ms=42359
WebView LOADED            elapsed_ms=42713
WebView TIMING            {"dcl_ms":1092,"load_ms":1100,"resources":3,"transfer_bytes":4474617}
```

- 预热页在 **4.28s** 完成，WebContent 进程在 backend import 期间已启动；
- 真实 load 的启动 gap 从约 **41.2s → 7.8s**；真实页面 `didFinish` 从 **73.0s → 42.7s**
  （不同 run，但方向明确；仍需固定环境 A/B + 多轮重复）；
- 仍有一个待查点：`HEALTH_READY`（26.7s）到 `LOAD_REQUESTED`（34.5s）主线程回调延迟约 7.8s；
  可能与模拟器 CPU 调度/主线程有关，需要进一步观测；
- WebView 内容进程终止恢复仍通过：`webcontent_terminated` → reload → 第二次 LOADED，
  恢复约 2.9s；第二次 timing `dcl_ms=670`（缓存命中）。
- 本轮 health：`backend_import=21744.4ms`、`to_first_health=24790.2ms`、uptime 25.6s；
  `ru_maxrss=212.3MB`。
- `ps` 内存：App ≈228MB；WebContent ≈225MB；Networking ≈43MB；GPU ≈52MB；
  App+WebContent ≈453MB，总计约 **548MB**（单次采样，仍偏高）。

### 结论

- 预热是有效的：WebView 启动不再等真实 load 才开始；
- 仍需 Release A/B、固定模拟器镜像/缓存、多轮均值；不能把单次 42.7s 当保证；
- 内存仍超 Android 约 300MB 参考目标，后续需 WebView/内存优化。

## 3.4 第五轮实测：Release 构建 A/B（run 51606456561）

本轮把模拟器构建从 Debug 切到 **Release**（仍为 iOS 18.6 模拟器，单次 run；不是严格受控 A/B）。

```json
{"uptime_seconds":30.9,"routes":73,
 "boot_ms":{"env":10.9,"backend_import":25344.1,"to_first_health":28718.1},
 "memory":{"maxrss":210767872,"unit":"bytes"}}
```

首次加载：

```text
PREWARM_DONE       elapsed_ms=3377
HEALTH_READY       elapsed_ms=30424
LOAD_REQUESTED     elapsed_ms=30431   ← 主线程延迟约 0.007s（上轮 7.8s 未复现）
DID_START          elapsed_ms=31602   ← load→didStart 约 1.17s（Debug 预热后 7.8s）
DID_COMMIT         elapsed_ms=32516
LOADED             elapsed_ms=33096   ← 首屏 didFinish 33.1s（Debug 预热后 42.7s；Debug 无预热 73.0s）
TIMING             {"dcl_ms":2170,"load_ms":2187,"resources":3,"transfer_bytes":4474617}
```

- Release 首次加载表现更好：gap 约 1.17s、真实页面约 33.1s；上一轮 7.8s 的主线程回调延迟未复现，
  说明它与环境/CPU 调度有关，非稳定代码路径。
- 但 **WebContent 被 kill 后的恢复本轮明显变慢**：terminated 在约 48s，
  `LOAD_REQUESTED (reload)` 59.5s，`DID_START` 130.1s，`LOADED` 146.8s；恢复约 99s，
  而上一轮为约 2.9s。第二次 page timing DCL 19.2s。说明 WebContent 重启/模拟器负载波动极大，
  **不能把恢复时间当作稳定指标**；CI 仍最终通过（`POC_LIFECYCLE_WEBVIEW_RECOVERY_OK`）。
- 内存采样：ru_maxrss 210.8MB；App ≈227MB、WebContent ≈207MB、Networking ≈48MB、GPU ≈51MB；
  App+WebContent ≈434MB，总计约 **533MB**（单次，仍偏高）。
- 结论：预热 + Release 对首次加载有效；仍需固定镜像、多轮均值，并单独优化 WebContent 重启/恢复路径。

## 3.5 第六轮实测：真实后台 → 前台（run 51609048004）

CI 用 `xcrun simctl launch` 启动模拟器 **Settings**（`com.apple.Preferences`）把 App 切到后台，
再用 `simctl launch com.zhishi.backendserverpoc` 切回前台。实测日志：

```text
15:08:25.579 ZHISHI_POC_LIFECYCLE background
15:08:34.679 ZHISHI_POC_LIFECYCLE foreground
15:08:34.680 ZHISHI_POC_LIFECYCLE reload_not_needed
```

- 后台停留约 **9.1s**；`didEnterBackground` / `willEnterForeground` 均真实触发；
- 前台后 `didLoadLocalPage` 仍为 true，页面无需重载（避免无谓 reload）；
- 全程 `Python initialized` 仍只出现 **1 次**、`server.start_in_thread()` 仍只 **1 次**；
- 回到前台后 `/health` 返回 200（`uptime_seconds=91.5`）；说明 App/Python 进程仍在、没有重复起服务；
- CI 断言通过。
- **已验证**：真实 background/foreground、WebContent 终止恢复（上一轮/本轮）；
  **未触发**：系统内存警告、真实内存压力。

### 本轮其他观测（波动仍大）

- `PREWARM_DONE` 7.0s；`HEALTH_READY` 34.9s；`LOAD_REQUESTED` 48.25s（主线程延迟约 13.3s）；
  `DID_START` 58.54s（load→didStart 约 10.3s）；`LOADED` 62.26s；页面 DCL 6.19s；
  `backend_import` 29.1s、`to_first_health` 32.3s。
  - 与上一轮 Release（33.1s 首屏、gap 1.17s）相比明显更慢，进一步说明模拟器/runner 波动巨大；
    需要固定镜像、多轮均值和更细的主线程/CPU 观测，不能宣称稳定性能。
- WebContent 终止恢复本轮约 **2.8s**（terminated 15:08:38.873 → LOADED 15:08:41.666）；
  上一轮约 99s、再上一轮 2.9s → 恢复耗时 2.8–99s 范围，需单独优化/验证。
- 内存：初始 ru_maxrss 209.5MB；后台回来后 233.75MB；
  `ps`：App ≈235MB、WebContent ≈207MB、Networking ≈52MB、GPU ≈52MB；总计约 **545MB**；
  App+WebContent ≈442MB（单次采样）。

## 3.6 第七轮实测：模拟器内存警告 + 全生命周期回归（run 51612561196）

### 真实内存警告（模拟器机制）

CoreSimulator 在设备数据目录创建 `var/run/memory_warning_simulation`；更新其 mtime 会向
模拟器 App 投递 UIKit 内存警告（与 Simulator 菜单 Debug → Simulate Memory Warning 同一机制）。
CI 本轮在 App 前台时 `touch "$HOME/Library/Developer/CoreSimulator/Devices/$UDID/data/var/run/memory_warning_simulation"`：

```text
15:25:15.652 ZHISHI_POC_LIFECYCLE background
15:25:20.928 ZHISHI_POC_LIFECYCLE foreground
15:25:20.928 ZHISHI_POC_LIFECYCLE reload_not_needed
15:25:23.451 ZHISHI_POC_LIFECYCLE memory_warning
15:25:24.992 ZHISHI_POC_LIFECYCLE webcontent_terminated
15:25:25.045 ZHISHI_POC_WEBVIEW_LOAD_REQUESTED elapsed_ms=45607 (reload)
15:25:26.862 ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=47424
```

- 内存警告被真实投递到 `AppDelegate` 的 `UIApplication.didReceiveMemoryWarningNotification` handler；
- 内存警告后 `/health` 仍 200（`uptime_seconds=44.4`）；`Python initialized` 仍只 **1 次**；
- `ru_maxrss` 从 213.1MB 上升到 242.7MB（峰值记录；handler 只记录不释放缓存，这是明确的降级策略）；
- 之后 WebContent kill/recovery 仍通过，本轮恢复约 **1.9s**。
- **已验证**：模拟器 background/foreground、模拟器内存警告、WebContent 终止恢复。
- **仍不能等同**：真机真实内存压力/系统 jetsam 回收、后台被系统终止后的完整冷恢复。

### 本轮启动（目前最快的一次，仍说明波动大）

```json
{"uptime_seconds":18.3,"routes":73,
 "boot_ms":{"env":1.2,"backend_import":14577.3,"to_first_health":17103.7},
 "memory":{"maxrss":213139456,"unit":"bytes"}}
```

```text
PREWARM_DONE       elapsed_ms=2457
HEALTH_READY       elapsed_ms=18052
LOAD_REQUESTED     elapsed_ms=18060
DID_START          elapsed_ms=18811   ← load→didStart 0.75s
LOADED             elapsed_ms=19629   ← 首屏 didFinish 19.6s
TIMING             {"dcl_ms":1268,"load_ms":1292,"resources":3,"transfer_bytes":4474617}
```

- 与前面几轮（Release 预热首屏 33.1s / 62.3s）相比，本轮 **19.6s** 为目前最好；
- `backend_import` 14.6s 也为最好；说明模拟器/runner 负载影响巨大，尚无稳定 SLA；
- `ps` 内存：App ≈233MB、WebContent ≈206MB、Networking ≈43MB、GPU ≈52MB；总计约 **534MB**。

## 3.7 第八轮：首屏优先 — stdlib bootstrap + API 代理（run 51712700464）

针对“backend import 20–60s、首屏太慢”，新增 `fastapi_app/ios_boot.py`（纯 stdlib）：

- 在 `ios_server.py` 里**先**启动 bootstrap（默认 `127.0.0.1:17778`），**再** `from src.main import app`；
- bootstrap 立即提供 `fastapi_app/web` 的真实前端静态文件（`/`、`/login`、assets、SPA fallback）；
- 合成 `GET /health` → 200（`status: ok, platform: ios-boot`），让前端健康探测通过；
- `/api/*` 通过 HTTP 代理到 backend `127.0.0.1:17777`；backend 尚未 ready 时请求会等待（默认 180s），
  已 ready 后转发并把 `Host` 改写成 `127.0.0.1:17778`，Cookie/Origin/CSRF 仍视为同源；
- `AppDelegate` 改为等 bootstrap 的 `/boot`（通常 <1s）即加载 `http://127.0.0.1:17778/`；
  真 backend 的 `/health` 单独在后台等待/记录（`ZHISHI_POC_HEALTH_READY`），不再阻塞首屏；
- 本机（Windows host）实测 bootstrap 静态、`/boot`、合成 `/health`、代理 setup/Cookie、
  代理跨站 Origin 403 均符合预期；真机/模拟器由 CI 端到端验证。

### 实测（run 51712700464）

```text
ZHISHI_POC_BOOT_READY          elapsed_ms=3524
ZHISHI_POC_WEBVIEW_LOAD_REQUESTED elapsed_ms=3693
ZHISHI_POC_WEBVIEW_DID_START    elapsed_ms=4854
ZHISHI_POC_WEBVIEW_LOADED      elapsed_ms=5838   ← 真实 SPA 首屏
ZHISHI_POC_WEBVIEW_TIMING      {"dcl_ms":1607,"load_ms":1613,"resources":3,"transfer_bytes":4474617}
ZHISHI_POC_HEALTH_READY        elapsed_ms=37047  ← 真 backend 后台就绪
```

- 首屏 **5.84s** 显示真实前端（上一轮 19.6–62.3s；70s+ 的是更早无预热轮）；
- 后端仍在后台继续 19.5s import / 37s 才 ready；期间前端依赖 API 的请求由 bootstrap 等待/代理；
- 全生命周期/上传/English/KB smoke 在本轮仍全部通过；background/foreground、内存警告、
  WebContent 恢复均通过；
- `/health`（backend）：`backend_import=19458.1ms`、`to_first_health=22987.4ms`、
  `memory.maxrss=212.8MB`（DOCX 后 271.5MB，诊断 import 造成；正常启动不加载 lxml/docx）。

### 边界/注意

- 这是“**先画面**”：真实 SPA 壳先显示；依赖 backend 的数据要等 `/api` 代理返回（不是数据就绪也提前）；
- bootstrap 代理是普通 HTTP（含 close-delimited 流式转发）；**SSE 长连接未在本轮验证**；
- 仅代理 `/api/*`；其它未知路径按静态 SPA fallback；`/uploads` 等非 `/api` 路径如需代理要单独确认；
- WebContent 重载后的第二次 `performance.timing` 出现过负值（浏览器 navigation timing 异常），
  不作为性能数据；首屏 timing 使用首次真实加载的值；
- 真机（iPhone XR）未运行；真机首屏/内存需按 [XR_DEVICE.md](./XR_DEVICE.md) 实测；
- 该架构提升的是首屏时间，不减少 backend 最终 ready 时间；如要缩短 API 就绪时间，仍需
  “按需拆分 backend import/路由”的后续工作（本轮尚未做）。

## 3.8 第九轮：按需加载 numpy（run 51720034184）

之前 `rag.py` 与 `asr.py` 在模块 import 时 `import numpy`；iOS 的 FTS-only 路径和英语听力
路由在启动时就会把它们带进来，导致 native numpy 被无谓加载（启动/内存成本）。

- 两个模块改为 `_LazyNumpy` 属性代理：只有真正访问 `np.xxx` 才 `import numpy`；
  ChromaStore / OnnxVectorStore / ASR 音频处理仍走相同 API；
- `/health.optional.numpy_loaded`（仅 CI 诊断）验证 **false**，CI 增加断言；
- 后端全量测试仍 **1318 passed, 1 skipped**（188.21s）；
- 首屏/生命周期 smoke 全部通过。

### 实测（run 51720034184）

```json
{"status":"ok","platform":"ios","routes":73,
 "frontend_port":17778,"bootstrap":true,
 "boot_ms":{"env":3.8,"backend_import":10280.7,"to_first_health":12776.9},
 "memory":{"maxrss":218345472,"unit":"bytes"},
 "optional":{"lxml":"6.1.3","docx":"1.2.0","numpy_loaded":false}}
```

```text
ZHISHI_POC_BOOT_READY     elapsed_ms=3675
ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=7827   ← 真实 SPA 首屏 7.83s
ZHISHI_POC_HEALTH_READY   elapsed_ms=14562  ← backend 14.56s ready
```

- `backend_import` **10.28s**（上一轮 19.46s；更早 25–32s），`to_first_health` 12.78s；
- backend 就绪从约 37s 降到 **14.56s**；首屏 7.83s（比上一轮 5.84s 慢，仍是环境波动）；
- 首屏仍比 backend ready 早约 7s；依赖 API 的数据由 bootstrap 代理等待；
- 内存：初始 ru_maxrss 218.3MB；DOCX 后 270.6MB；ps App ≈254MB、WebContent ≈203MB、
  Networking ≈39MB、GPU ≈46MB，总计约 **541MB**；
- 注意：这只是“去掉了启动时不需要的 numpy”；**backend 其余 import（tina/kb 等）仍较重**，
  继续按需拆分路由/重依赖仍可再降；目前是单次观测，不是稳定 A/B。

## 3.9 第十轮：按需加载 KB/parse 路由（run 51725719355）

`src.main` 之前 eager import `api.kb`（连带 `services.kb`/`rag`/`export` 等）与 `api.parse`，并在启动时同步跑 KB 初始化。
本轮（共享 backend 改动，Android/desktop 同源受益）：

- `kb` / `parse` 路由改为 **lazy include**：首次请求 `/api/v1/kb/*` 或 `/api/v1/parse/*` 时，
  由 HTTP 中间件 import 并 `include_router`；`/openapi.json`、`/docs` 会触发全部加载；
- FastAPI 0.165 的 `_IncludedRouter` 会追加在 SPA catch-all 之后，因此加载后将其移到
  `/{full_path:path}` 之前，保持 SPA fallback 正常（本机 + CI 已验证）；
- KB 初始化（默认分区、合并、中断解析恢复）从 `_on_startup` 移到 `_ensure_kb_ready()`：
  启动后延迟 2s 在后台线程跑；首个 KB/parse 请求会同步等它完成；避免阻塞 `/health`、auth、前端；
- `main` 顶层移除 `services.kb`、`kb_router`、`parse_router` eager import。
- 本机（Windows host，非 iOS）`import src.main`：**约 5.3s → 1.85s**；`services.kb`/`api.kb` 不再进入启动 import。
- 后端全量测试：**1318 passed, 1 skipped**（227.91s）。

### iOS 实测（单次，波动大，不能宣称稳定改善）

```json
{"status":"ok","platform":"ios","routes":71,
 "frontend_port":17778,"bootstrap":true,
 "boot_ms":{"env":3.7,"backend_import":18837.3,"to_first_health":26604.4},
 "memory":{"maxrss":204341248,"unit":"bytes"},
 "optional":{"lxml":"6.1.3","docx":"1.2.0","numpy_loaded":false}}
```

```text
ZHISHI_POC_BOOT_READY     elapsed_ms=5217
ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=9615   ← 首屏 9.62s
ZHISHI_POC_HEALTH_READY   elapsed_ms=46247  ← backend ready（首次 health 26.6s）
```

- routes 初始 71（KB/parse 作为 `_IncludedRouter` 尚未装载），首 KB 请求后 72；
- 内存初始 204.3MB（上一轮 lazy numpy 218.3MB；KB lazy 前 187.5MB）；DOCX 后 269.2MB；
- **iOS 本轮 backend import 18.84s / health ready 46.25s，反而比上轮 10.28s / 14.56s 慢**：
  - 连续两轮（immediate 18.51s、delayed 18.84s）都高于上一轮，但 host 明显下降；
  - 说明 iOS 单次结果受 runner/模拟器负载影响极大，且后台 KB 线程与主路径仍有 CPU 竞争；
  - **不能据此宣称 iOS 启动已改善**；需要固定镜像/多轮 A/B，并考虑进一步推迟/取消后台 KB 预热或拆 tina/plugins/agents。
- 全业务/上传/生命周期 smoke 仍通过；SPA fallback 正常。

## 3.10 第十一轮：继续 lazy LLM/agent 路由（run 51773747664）

在 lazy KB/parse 基础上，继续把会拉入 `core.llm` / agents / chat 服务的路由改为按需加载：

- 延迟加载：`questions`、`chat`、`tutor`、`companion`、`quiz`、`study-plan`、
  `learning`（reports/training/dashboard suggestions）、`onboarding`（me/profile、onboarding/session）；
- 启动时路由约 61（host）/ 63（iOS 带 web）；首次请求命中相应前缀时才 include；
  `/openapi.json`、`/docs` 触发全部；SPA catch-all 顺序保持正确；
- 只有 KB/parse 会先 `_ensure_kb_ready()`；chat/questions 等不会无谓拉 KB 初始化；
- host（Windows）`import src.main` 进一步 **约 1.85s → 1.52s**（最初 5.3s）；`core.llm` 不在启动 import；
- 后端全量：**1318 passed, 1 skipped**（196.20s）；
- CI 业务/上传/生命周期 smoke 全部通过。

### iOS 实测（run 51773747664，单次，仍高度波动）

```json
{"routes":63,"boot_ms":{"env":2.9,"backend_import":25070.2,"to_first_health":31215.4},
 "memory":{"maxrss":207364096,"unit":"bytes"},
 "optional":{"lxml":"6.1.3","docx":"1.2.0","numpy_loaded":false}}
```

```text
ZHISHI_POC_BOOT_READY 4902ms
ZHISHI_POC_WEBVIEW_LOADED 22612ms
ZHISHI_POC_HEALTH_READY 34825ms
```

- 本轮 iOS 首屏 22.6s、backend import 25.07s / health 31.2s，**比上一轮更慢**；
- 这已是连续多轮出现 10–25s import、5.8–22.6s 首屏、甚至 73–153s 异常；
  **iOS 单次 CI 已不适合判断优化效果**；host import 的下降（5.3→1.52s）是稳定的代码级证据，
  但 iOS/Android 实际体验需固定设备/镜像多轮测量；
- 内存：初始 maxrss 207.4MB；ps App≈247MB、WebContent≈168MB、Networking≈39MB、GPU≈30MB；
  本轮恢复耗时约 153s（异常高，非稳定指标）。

### 结论

- 按需加载链路已覆盖 numpy、KB/parse、LLM/agent 路由；
- 继续盲目加 lazy 不解决问题，下一步应做 **固定环境多轮 A/B + Android 实测**；
- 仍需拆的重启动依赖：`tina`/插件注册（Tools 初始化）、`plugins.registry`、若干 services；
- 真机 XR 未测；部署需 Mac/Xcode/签名。

## 4. 仍未验证 / 下一步

- ❌ 内存：Python 进程 RSS、峰值、WebView 内容进程内存、PDF 解析/模型推理峰值；
- ❌ 冷启动与 backend import 的稳定 A/B 基准；Release 构建对比；
- ❌ 前端从 backend ready 到 `didFinish` 的 34s 拆解与优化；
- ❌ 后台/前台、内存警告、WKWebView 内容进程终止的实际触发验证；
- ❌ 真机性能、Xcode Instruments、SSE 长连接稳定性、HTTP 延迟；
- ❌ 模型推理（ONNX/ASR）本身仍未接入 iOS。

下一步：在 backend 增加 `resource.getrusage`/mach 内存采样；用 Release 构建和固定
缓存做启动 A/B；拆分前端首屏；再用 `simctl`/XCTest 或真机触发生命周期事件。
