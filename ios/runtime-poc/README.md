# 知拾 iOS Runtime PoC（Phase 2）

这是 iOS 本地 Python 运行时的**独立最小验证工程**：不引入完整业务代码，只验证：

- `Python.xcframework` 是否能在 iOS 模拟器/ARM64 设备上链接并嵌入；
- 用 `PyConfig` 初始化 CPython，模块搜索路径指向 App 的 `python/` 和 `app/`；
- Python 后端在**独立工作线程**运行，stdout/stderr 接入原生日志；
- Python 标准库 HTTP 服务监听 `127.0.0.1:17777`；
- WKWebView 加载该本地服务页面，并通过 JS 回写 `webview_loaded` 状态；
- 8 个标准库模块：`asyncio / threading / socket / sqlite3 / ssl / hashlib / json / pathlib`。

> 这不是最终 iOS App，也不包含 FastAPI/Pydantic/ONNX/PDF/ASR。
> Phase 3 及之后的依赖路线见 [依赖兼容性报告](../../docs/ios/DEPENDENCY_COMPATIBILITY.md)。

## 已验证（2026-12-24，CI run `51536898048`）

- 模拟器 iPhone 16 Pro / iOS 18.5：`Python 3.13.18` 启动成功；
  `asyncio / threading / socket / sqlite3 / ssl / hashlib / json / pathlib` 全部 `ok`；
  WKWebView 加载本地页面并回写 `webview_loaded=true`；CI 输出 `POC_SIMULATOR_OK`。
- ARM64 真机 `generic/platform=iOS`：unsigned 编译、链接、嵌入 `** BUILD SUCCEEDED **`。
- 详细环境、日志和集成错误见 [Phase 2 验收记录](../../docs/ios/PHASE2_ACCEPTANCE.md)。

> 真机**运行**、签名/公证、App Store 审核仍未验证；不要用编译成功代替真机运行。

## 文件

```text
ios/runtime-poc/
  project.yml                         XcodeGen 工程定义
  PythonRuntimePoC/
    AppDelegate.swift                 UIWindow + WKWebView + 健康检查 + 兜底状态
    PythonRuntime.h/.m                独立 PythonRuntime 模块（PyConfig / 线程 / 日志）
    main.swift                        UIKit 入口
    Info.plist                        仅本地 ATS 例外
  app/server.py                       Python 标准库 HTTP 服务（Phase 2）
  app_packages/                       Phase 3 第三方依赖的安装目标（当前为空）
  scripts/prepare.sh                  下载固定版本 XCframework + 生成工程
```

`Python.xcframework`、`.xcodeproj`、`build/` 不入库；由脚本和 CI 生成。

## 本地 macOS 构建

前置：Xcode、`xcodegen`（`brew install xcodegen`）。

```bash
bash ios/runtime-poc/scripts/prepare.sh
cd ios/runtime-poc
xcodebuild -project PythonRuntimePoC.xcodeproj -scheme PythonRuntimePoC \
  -configuration Debug -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath build CODE_SIGNING_ALLOWED=NO build
```

## CI

工作流：`.github/workflows/ios-runtime-poc.yml`（`macos-15`）。

步骤如下：

1. 下载并校验 `Python-Apple-support 3.13-b20`（SHA256 固定）；
2. 生成 Xcode 工程；
3. 构建模拟器 App；
4. 在 iPhone 模拟器安装并启动，轮询 `http://127.0.0.1:17777/health`；
5. 调 `/api/modules` 断言 8 个标准库模块都可用；
6. 轮询 `/api/state` 直到 `webview_loaded=true`，证明 WKWebView 确实加载了 Python 服务页面并执行了 JS；
7. 构建 ARM64 真机（`generic/platform=iOS`，`CODE_SIGNING_ALLOWED=NO`）做编译检查。

**CI 只证明模拟器运行 + 真机编译，不等于真机运行/签名/App Store 通过。**


## Phase 3：FastAPI / Pydantic v2 PoC（已通过 CI）

同一 Xcode 工程新增 `FastAPIPoC` target，复用 `PythonRuntime` 与 WKWebView 外壳：

- `fastapi_app/fastapi_server.py`：FastAPI 0.165.1 + Uvicorn 0.54.0 +
  Pydantic 2.14.4 + 自建 pydantic-core 2.50.5；`workers=1, loop=asyncio, http=h11,
  reload=False, log_config=None`；监听 `127.0.0.1:17777`。
- `scripts/prepare_fastapi_deps.sh`：按模拟器/真机切片安装固定依赖，固定
  pydantic-core iOS wheel 的 SHA256；详见 `ios/wheels/README.md`。
- 验证：GET/POST、JSON、Pydantic 422、multipart 上传、SSE、SQLite、
  HTTPS 证书校验（certifi）、WKWebView 页面；ARM64 设备编译通过。
- 验收记录：[Phase 3 验收记录](../../docs/ios/PHASE3_ACCEPTANCE.md)
- CI：[iOS FastAPI Runtime PoC](https://github.com/wangchuri/zhishi/actions/runs/51548222230)

> Phase 3 使用自建 `pydantic-core 2.50.5` iOS wheel + `pydantic 2.14.4`，
> 与当前桌面/backend 版本对齐。早期 PySwift 2.46.4 fallback 记录见验收文档。


## Phase 5：真实 backend 导入探测（已通过 CI）

- `fastapi_app/backend_probe.py`：在 iOS 进程内 `import src.main`，检查 iOS 路径与
  SQLAlchemy/numpy/cryptography 加载；`GET /api/backend-import` 返回 71 routes。
- `scripts/prepare_backend_deps.py`：按 `ios/wheels/native_lock.json` 校验并安装
  SQLAlchemy/numpy/cryptography/greenlet/cffi/MarkupSafe/PyYAML 等，构建两个切片；
  把 `backend/src`、`prompts`、`skills`、`official_plugins` 复制到 `fastapi_app/`（生成物）。
- CI：[iOS FastAPI Runtime PoC #51572982759](https://github.com/wangchuri/zhishi/actions/runs/51572982759)；
  模拟器真实 backend 导入成功（首次约 27.2s），ARM64 设备编译成功。
- 验收记录：[Phase 5 导入探测记录](../../docs/ios/PHASE5_IMPORT_PROBE.md)
- **尚未挂载真实 71 条路由，也未托管真实前端 dist。**


## Phase 5：真实 backend + 真实前端（已通过 CI）

- `fastapi_app/ios_server.py`：真实后端入口，准备 iOS 数据/config 后 `from src.main import app`；
  WKWebView 加载真实前端 dist。
- 新增 `BackendServerPoC` target；CI 构建前端 → 复制 `dist` 到 `fastapi_app/web` →
  构建 App → 模拟器验证。
- 实测：`/health` 73 routes；`/` / `/login` / 静态 JS 200；`/api/v1/auth/setup` 设置
  HttpOnly Cookie；带 Cookie 访问 `/api/v1/system/mineru` 200；无 Cookie 401；
  跨站 Origin 写请求 403；WKWebView 日志 `ZHISHI_POC_WEBVIEW_LOADED`。
- CI：[iOS Real Backend Server PoC #51579947506](https://github.com/wangchuri/zhishi/actions/runs/51579947506)
- 验收：[Phase 5 真实 backend/前端验收](../../docs/ios/PHASE5_SERVER_ACCEPTANCE.md)
- 仍未做：真实业务全流程、Capacitor iOS、真机、性能。

## 已知限制（Phase 2）

- 尚未接 Capacitor/正式 iOS 工程；当前用原生 WKWebView 验证最小闭环。
- 未实现后台/前台、内存警告、WebView 内容进程重建等生命周期；Phase 7。
- 未实现 FastAPI/Pydantic/SQLite FTS5/ONNX/PDF/ASR；这些依赖的 iOS 兼容性见报告。
- 未实现文件上传、Cookie/SSE、插件、同步、登录和真实前端页面。
- `AppDelegate` 仅在启动时启动一次 Python；重复启动由 `PythonRuntime` 保证一次。

## 首屏优先 / iPhone XR（2026-12-25）

- `fastapi_app/ios_boot.py`：纯 stdlib bootstrap。backend import 前先监听 `127.0.0.1:17778`，
  立即提供真实前端 `fastapi_app/web`（`/boot`、`/`、assets），合成 `/health`；
  `/api/*` 等待并代理到 `127.0.0.1:17777`（Host 改写为 17778 保持同源 Cookie/CSRF）。
- `AppDelegate` 等 `/boot` 即加载 17778 的真实 SPA，另在后台等 backend `/health` 并记录；
  首轮 CI 实测真实首屏约 **5.84s**（backend 约 37s ready）。
- 真机部署见 [iPhone XR 部署](../../docs/ios/XR_DEVICE.md) 与
  `scripts/build_device.sh`；**需要 Mac/Xcode/你的签名，尚未在真机验证**。
- 注意：先显示的是真实 SPA 壳；依赖 API 的数据会等待 proxy；SSE 长连接未验证；
  backend 最终 ready 时间未因本改动缩短（按需拆分路由是后续工作）。
