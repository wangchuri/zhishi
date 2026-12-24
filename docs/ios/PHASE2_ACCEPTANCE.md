# Phase 2 验收记录：最小 CPython + HTTP + WKWebView

日期：2026-12-24
CI：[iOS Python Runtime PoC #51536898048](https://github.com/wangchuri/zhishi/actions/runs/51536898048)（成功）
分支：`feat/ios-runtime-poc`，提交 `5d4df27`（本次验收版本；后续仅格式化/文档改动）

## 1. 环境

| 项 | 值 |
|---|---|
| Runner | `macos-15-intel`（GitHub Hosted） |
| Xcode | 16.4（`16F6`） |
| Simulator | iPhone 16 Pro，iOS 18.5（`22F77`） |
| Python 运行时 | Python-Apple-support `3.13-b20`，CPython 3.13.18 |
| Python 版本一致性 | 与 Android Chaquopy 的 Python 3.13 主版本一致 |
| 工程生成 | XcodeGen 2.49.1（固定版本 + SHA256） |
| 运行时下载 | `Python-3.13-iOS-support.b20.tar.gz`，SHA256 固定校验 |

## 2. 验收结果

### 2.1 模拟器运行 ✅

CI 日志关键输出：

```text
Simulator UDID=FDBCA79A-8A44-4802-AC6C-4E574CCB166E
health ready after 3 attempts
all 8 stdlib modules ok
--- WKWebView loaded state ---
{"webview_loaded": true, "requests": 8}
POC_SIMULATOR_OK
```

- `/health` 返回：

```json
{"status":"ok","platform":"ios","python":"3.13.18","implementation":"cpython",
 "data_dir":".../Library/Application Support/ZhishiRuntimePoC",
 "uptime_seconds":0.8,"webview_loaded":false}
```

- `/api/modules` 返回：

```json
{"asyncio":"ok","threading":"ok","socket":"ok","sqlite3":"ok",
 "ssl":"ok (OpenSSL 3.5.10 1 Dec 2026)","hashlib":"ok","json":"ok","pathlib":"ok"}
```

- `webview_loaded: true` 来自页面 JS 的 `POST /api/webview-loaded`，证明：
  WKWebView 确实加载了 Python 服务提供的本地 HTML，并执行了 JS；不是只验证 HTTP 端口。

### 2.2 ARM64 真机编译检查 ✅（仅编译）

```text
- xcodebuild -sdk iphoneos -destination 'generic/platform=iOS' \
  ARCHS=arm64 CODE_SIGNING_ALLOWED=NO build
** BUILD SUCCEEDED **
```

这只证明 ARM64 真机 slice 能编译、链接、嵌入（未签名）。
**未在物理 iPhone 上安装运行，也未做签名/公证。**

### 2.3 架构验收

- `Python.xcframework` 链接并嵌入 App（`embed: true`）。
- `PyConfig` 初始化解释器，工作线程为独立 `NSThread`，主线程保持 UI 响应。
- Python 标准库 HTTP 服务绑定 `127.0.0.1:17777`（非 `0.0.0.0`）。
- stdout/stderr 通过管道进入 `PythonRuntime`，同时写 `runtime.log` 和 `os_log`。
- 解释器只初始化一次（`started` 状态 + 共享单例）。
- WKWebView 加载本地页面；ATS 只开 `NSAllowsLocalNetworking`，未全量关闭。
- 数据目录为 Application Support；App Bundle 只读。

## 3. 集成期实际错误与修复

这些是本次 iOS 集成中真实遇到并修复的问题，供 Phase 3+ 参考：

| 现象 | 原因 | 修复 |
|---|---|---|
| Post-build 脚本 `rsync ... lib-arm64 x86_64/: No such file` | Python-Apple-support `utils.sh` 用 `$ARCHS` 拼 `lib-$ARCHS`，模拟器 universal 构建时 `ARCHS="arm64 x86_64"` | 模拟器只构建当前宿主架构（`ONLY_ACTIVE_ARCH=YES ARCHS=$(uname -m)`），设备构建 `ARCHS=arm64` |
| `EXPANDED_CODE_SIGN_IDENTITY_NAME: unbound variable` | 无签名 CI 下 Xcode 不提供该变量，`utils.sh` 仍执行 `codesign` | 在脚本中为两个签名变量补 ad-hoc 默认值 `"-"` |
| `Import server.py failed` | `PyConfig.module_search_paths` 的插入在本次 iOS 运行中没有进入 `sys.path`；`sys.path` 只有 stdlib 与 site-packages | 初始化后用 `PySys_GetObject("path")` + `PyList_Insert` 显式插入 App 的 `app/` 目录；并记录 `sys.path` 以便排查 |
| 解释器初始化后卡死、日志无限递归 | `NSLog` 写到 stderr；stderr 已 `dup2` 到 Python 日志管道；`appendLog` 又调用 `NSLog`，形成“日志→管道→日志”回环 | 管道回调与 `logHandler` 不再写 stderr/NSLog；只用 `os_log` + `runtime.log` 文件 |
| `log show` 收集日志耗时很长 | 模拟器统一日志量大、格式复杂 | 改为 App 内写 `runtime.log`，CI 从 App 容器读取；避免在冒烟步骤调用 `log show` |
| 模拟器首次启动耗时很长 | 新模拟器首次启动要执行 Data Migration | 已留足超时；后续可评估预启动设备或专用 runner |

## 4. 未验证 / 不通过项（不得当作通过）

- ❌ 物理 ARM64 真机安装与运行（只有 unsigned 编译）。
- ❌ 真机签名、Provisioning Profile、TestFlight、App Store 审核。
- ❌ App 进入后台/回前台、内存警告、WKWebView 内容进程重建、系统回收后重启。
- ❌ 冷启动耗时、内存峰值、文档解析峰值、ASR/ONNX 推理内存。
- ❌ 大文件上传、SSE 长连接、Cookie/CSRF/Origin 完整链路（Phase 2 还没有这些功能）。
- ❌ FastAPI/Pydantic/SQLAlchemy/ONNX/PDF/ASR/插件——Phase 3+。
- ❌ 正式 Capacitor iOS 工程接入；当前为原生 WKWebView PoC。

## 5. 复现方式

```bash
# 在 macOS 上；或直接触发 GitHub Actions 工作流
bash ios/runtime-poc/scripts/prepare.sh
cd ios/runtime-poc
xcodebuild -project PythonRuntimePoC.xcodeproj -scheme PythonRuntimePoC \
  -configuration Debug -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath build ONLY_ACTIVE_ARCH=YES ARCHS="$(uname -m)" \
  CODE_SIGNING_ALLOWED=NO build

# 设备编译检查
xcodebuild -project PythonRuntimePoC.xcodeproj -scheme PythonRuntimePoC \
  -configuration Release -sdk iphoneos -destination 'generic/platform=iOS' \
  -derivedDataPath build-device ARCHS=arm64 \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build
```

CI 会自动执行构建、模拟器冒烟、设备编译，并上传日志。
