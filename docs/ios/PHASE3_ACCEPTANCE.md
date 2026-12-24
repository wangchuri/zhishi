# Phase 3 验收记录：FastAPI + Uvicorn + Pydantic v2

日期：2026-12-24
CI：[iOS FastAPI Runtime PoC #51548222230](https://github.com/wangchuri/zhishi/actions/runs/51548222230)（自建 pydantic-core 2.50.5；结果以该 run 为准）
分支：`feat/ios-runtime-poc`，提交 `2e84f3e`

## 1. 环境与依赖

| 项 | 值 |
|---|---|
| Runner | `macos-15-intel` |
| Xcode / SDK | Xcode 16.4 / iOS 18.5 |
| Simulator | iPhone 16 Pro，iOS 18.5 |
| Python | Python-Apple-support `3.13-b20` / CPython 3.13.18 |
| FastAPI | 0.165.1 |
| Starlette | 1.11.2 |
| Pydantic | 2.14.4 |
| pydantic-core | 2.50.5 |
| Uvicorn | 0.54.0（`workers=1, loop=asyncio, http=h11, reload=False, log_config=None`） |
| certifi | 2026.11.20 |
| pydantic-core 来源 | **自建**：cibuildwheel 4.4.0 + Rust 1.100.1 在 macOS CI 构建（`ios/wheels/prebuilt/`）；SHA256 固定（见下） |
| 安装方式 | `pip install --target ... --platform ios_... --python-version 3.13 --implementation cp --abi cp313 --only-binary=:all:` |

### 1.1 版本基线

- 当前 backend 代码与桌面端使用 **Pydantic 2.14.4 / pydantic-core 2.50.5**；
  Phase 3 已用**自建 iOS wheel** 对齐这两个版本，不再依赖第三方 wheel。
- 构建：`cibuildwheel 4.4.0 --platform ios`，Rust 1.100.1，Xcode 16.4 /
  iOS SDK 18.5，`IPHONEOS_DEPLOYMENT_TARGET=15.0`；产物为
  `cp313-ios_15_0_x86_64_iphonesimulator` 与 `cp313-ios_15_0_arm64_iphoneos`。
- 构建 CI：[iOS Python Wheels #51542624286](https://github.com/wangchuri/zhishi/actions/runs/51542624286)
  （成功；2 wheels，23 分钟）。详见 `ios/wheels/README.md`。
- 历史：自建完成前，曾用 PySwift/BeeWare 的 `pydantic_core 2.46.4` +
  `pydantic 2.14.4` 跑通相同 FastAPI 栈（CI #51542264084），作为 fallback 记录保留。
- 不得将不同 pydantic / pydantic-core 版本混装。

### 1.2 固定 wheel 校验值

```text
pydantic_core-2.50.5-cp313-cp313-ios_15_0_x86_64_iphonesimulator.whl
fd951a2278359c6d304098c6b47c71639b857a2fdb616a5665ec537360ccfb42

pydantic_core-2.50.5-cp313-cp313-ios_15_0_arm64_iphoneos.whl
54588149e4881a64c7310e440411c76a7a661ff9ab5659245e51535c483adf41
```

来源：`ios/wheels/prebuilt/`（cibuildwheel CI 产物；SHA256 与 wheels 日志一致）。
脚本 `ios/runtime-poc/scripts/prepare_fastapi_deps.sh` 会校验 SHA256 并按
模拟器 / 真机切片安装。

## 2. 验收结果

### 2.1 `/health`

```json
{"status":"ok","platform":"ios","python":"3.13.18","implementation":"cpython",
 "framework":"fastapi","fastapi":"0.165.1","starlette":"1.11.2",
 "pydantic":"2.14.4","pydantic_core":"2.50.5","uvicorn":"0.54.0",
 "certifi":"2026.11.20","webview_loaded":false}
```

### 2.2 `/api/modules`

```json
{"asyncio":"ok","threading":"ok","socket":"ok","sqlite3":"ok",
 "ssl":"ok (OpenSSL 3.5.10 1 Dec 2026)","hashlib":"ok","json":"ok","pathlib":"ok",
 "pydantic-v2":"ok","pydantic-validate":"ok",
 "fastapi":"ok (0.165.1)","uvicorn":"ok (0.54.0)"}
```

### 2.3 普通 GET/POST + JSON + 校验

- `POST /api/echo {"message":"hello 知拾","count":2}` → 200，
  `{"echo":"hello 知拾 hello 知拾","count":2,"validated":true}`。
- 非法请求 `{"message":"hello","count":99}` → 422，Pydantic 返回
  `less_than_equal` 校验错误。

### 2.4 文件上传

`POST /api/upload`（multipart，`ios-upload.txt`，17 字节）：
- 200；`size=17`；`sha256=706b7f32...`；文件名与 content type 保留。

### 2.5 SSE

`GET /api/sse`：
- 200，`text/event-stream`，3 条 `data:`，分别 `index=1/2/3`；
- 页面用 `EventSource` 同样收到 3 条；`/api/state` 中 `sse_completed=true`。

### 2.6 SQLite

`GET /api/sqlite` 写入/读取 Application Support 下 SQLite：
- 200；`rows=2`；数据库路径位于 App 容器
  `Library/Application Support/ZhishiRuntimePoC`，不在 App Bundle。

### 2.7 HTTPS 外部 API + 证书校验

`GET /api/https`：
- 请求 `https://example.com`，200，读取 577 字节；
- `certificate_verified=true`；使用 `certifi` 的 CA bundle
  （App 内 `python/lib/python3.13/site-packages/certifi/cacert.pem`）；
- **未关闭 TLS 校验**。

### 2.8 WKWebView 同源加载

- WKWebView 加载 `http://127.0.0.1:17777/`；
- 页面 JS 调用 `/health`、`/api/modules`、`/api/echo`、`/api/sqlite`、
  `/api/https`、`/api/upload`、`EventSource('/api/sse')`；
- 全部成功后 `POST /api/webview-loaded`；
- `/api/state` → `{"webview_loaded":true,"sse_completed":true,"requests":0}`。

### 2.9 ARM64 真机编译检查 ✅（仅编译）

- `xcodebuild -sdk iphoneos -destination 'generic/platform=iOS' ARCHS=arm64 CODE_SIGNING_ALLOWED=NO build`：
  **BUILD SUCCEEDED**。
- 设备构建使用了 `pydantic_core-2.50.5-...-ios_15_0_arm64_iphoneos.whl`；
  构建日志显示：
  `site-packages/pydantic_core/_pydantic_core.cpython-313-iphoneos.so`
  被转换为 `Frameworks/pydantic_core._pydantic_core.framework`。
- **未在物理 iPhone 上运行**，也没有签名/公证。

### 2.10 其他验证

- 同一 `fastapi_server.py` 在本机 Windows + 匹配依赖上跑通相同端点
  （作为业务逻辑层单测，非 iOS 验收）。
- `uvicorn.run` 在独立 Python 线程中启动；主线程保持 UI 响应；无子进程、无 reload。

## 3. 实际错误与修复

| 现象 | 原因 | 修复 |
|---|---|---|
| 需要 Pydantic v2 但 PyPI 无 pydantic-core iOS wheel | pydantic-core 是 Rust 扩展 | Phase 3 先用 PySwift/BeeWare 的固定 2.46.4 wheel + pydantic 2.14.4；同时开启 cibuildwheel 2.50.5 自建实验 |
| `pip install --target` 在宿主环境报依赖冲突 | `--target` 不隔离宿主已安装包 | 固定完整传递依赖并用 `--no-deps` 安装；CI 是干净环境 |
| FastAPI 0.165.1 额外依赖 `opentelemetry-api` | 新版 FastAPI 引入 | 纳入固定 requirements，不能只装 FastAPI/Starlette/Pydantic |
| `rustup target add aarch64-apple-ios-simulator` 在 Rust 1.100.1 报错 | runner 的 stable toolchain 不支持该 target | 当前只构建 `aarch64-apple-ios` + `x86_64-apple-ios`；Apple Silicon 模拟器另行验证 |
| ios-device 切片的 pydantic-core `.so` 与模拟器切片不同 | iOS 模拟器/真机 ABI 不同 | `fastapi_app_packages/{ios-simulator,ios-device}` 分开安装；Xcode 脚本按 `PLATFORM_NAME` 选择 |
| 构建时 pydantic-core 原生扩展需被 Python-Apple-support 处理 | iOS 不能直接加载普通 `.so` | 复用 `install_site_packages` → `process_dylibs`，生成 `pydantic_core._pydantic_core.framework` |

## 4. 未验证 / 下一步

- ❌ 完整 backend（SQLAlchemy 全量、chromadb、fastembed、PyMuPDF、lxml、sherpa-onnx、
  soundfile、cryptography 等）尚未接入 iOS。
- ❌ 真机运行、签名/公证、App Store。
- ❌ Capacitor iOS 接入、真实前端 dist、Cookie/CSRF/Origin 全链路、SSE 长连接稳定性。
- ❌ 冷启动/内存/性能测量、后台与内存回收。
- 下一步：
  1. 用自建 wheel 的 FastAPI PoC CI run 结果更新本记录（若失败先修复，不改架构）；
  2. 为 `backend/src` 增加 `is_ios()` / `ZHISHI_IOS_DATA` / `frontend_dist_dir` 分支，
     用 `server.py` 同源托管真实前端，再逐项引入 backend 依赖（先 SQLAlchemy/cryptography/PyYAML）。
