# Phase 3 验收记录：FastAPI + Uvicorn + Pydantic v2

日期：2026-12-24
CI：[iOS FastAPI Runtime PoC #51542264084](https://github.com/wangchuri/zhishi/actions/runs/51542264084)（成功）
分支：`feat/ios-runtime-poc`，提交 `31ecdb8`

## 1. 环境与依赖

| 项 | 值 |
|---|---|
| Runner | `macos-15-intel` |
| Xcode / SDK | Xcode 16.4 / iOS 18.5 |
| Simulator | iPhone 16 Pro，iOS 18.5 |
| Python | Python-Apple-support `3.13-b20` / CPython 3.13.18 |
| FastAPI | 0.165.1 |
| Starlette | 1.11.2 |
| Pydantic | 2.13.4 |
| pydantic-core | 2.46.4 |
| Uvicorn | 0.54.0（`workers=1, loop=asyncio, http=h11, reload=False, log_config=None`） |
| certifi | 2026.11.20 |
| pydantic-core 来源 | PySwift / BeeWare mobile wheel index，cp313 iOS wheel；SHA256 固定（见下） |
| 安装方式 | `pip install --target ... --platform ios_... --python-version 3.13 --implementation cp --abi cp313 --only-binary=:all:` |

### 1.1 为什么是 pydantic 2.13.4 / pydantic-core 2.46.4

- 当前 backend 代码使用 Pydantic v2 API（`ConfigDict`、`model_dump` 等），
  需要 pydantic-core 原生扩展。
- PyPI 上 `pydantic-core 2.50.5`（当前本地/桌面版本）没有 iOS wheel；
  PySwift 索引当前可用的 cp313 iOS wheel 为 `2.46.4`，对应 `pydantic==2.13.4`。
- FastAPI 0.165.1 要求 `pydantic>=2.9.0`，`2.13.4` 满足；**功能验证通过**。
- 这只是 Phase 3 的 PoC 基线；正式接入前需决定：
  1. 自建 `pydantic-core 2.50.5`（见 `ios/wheels/` 的 cibuildwheel 实验），或
  2. 接受 iOS 使用 pydantic 2.13.4 / pydantic-core 2.46.4 并记录版本差异。
- 不得将不同 pydantic / pydantic-core 版本混装。

### 1.2 固定 wheel 校验值

```text
pydantic_core-2.46.4-cp313-cp313-ios_13_0_x86_64_iphonesimulator.whl
73393df6febfef9e50b7888a4958bcaa71f691d6dff2276c8283ed2a6b5b3fff

pydantic_core-2.46.4-cp313-cp313-ios_13_0_arm64_iphoneos.whl
86c16d43bad7fbaa6dbd9aab124d34ab32965dc524803cb2f9170aff267b3dc0
```

来源：`https://api.anaconda.org/download/PySwift/pydantic_core/2.46.4/...`
（PySwift / BeeWare 移动端 wheel 索引）。脚本 `ios/runtime-poc/scripts/prepare_fastapi_deps.sh`
会校验 SHA256 并按模拟器 / 真机切片安装。

## 2. 验收结果

### 2.1 `/health`

```json
{"status":"ok","platform":"ios","python":"3.13.18","implementation":"cpython",
 "framework":"fastapi","fastapi":"0.165.1","starlette":"1.11.2",
 "pydantic":"2.13.4","pydantic_core":"2.46.4","uvicorn":"0.54.0",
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
- 设备构建使用了 `pydantic_core-2.46.4-...-ios_13_0_arm64_iphoneos.whl`；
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
| 需要 Pydantic v2 但 PyPI 无 pydantic-core iOS wheel | pydantic-core 是 Rust 扩展 | Phase 3 先用 PySwift/BeeWare 的固定 2.46.4 wheel + pydantic 2.13.4；同时开启 cibuildwheel 2.50.5 自建实验 |
| `pip install --target` 在宿主环境报依赖冲突 | `--target` 不隔离宿主已安装包 | 固定完整传递依赖并用 `--no-deps` 安装；CI 是干净环境 |
| FastAPI 0.165.1 额外依赖 `opentelemetry-api` | 新版 FastAPI 引入 | 纳入固定 requirements，不能只装 FastAPI/Starlette/Pydantic |
| ios-device 切片的 pydantic-core `.so` 与模拟器切片不同 | iOS 模拟器/真机 ABI 不同 | `fastapi_app_packages/{ios-simulator,ios-device}` 分开安装；Xcode 脚本按 `PLATFORM_NAME` 选择 |
| 构建时 pydantic-core 原生扩展需被 Python-Apple-support 处理 | iOS 不能直接加载普通 `.so` | 复用 `install_site_packages` → `process_dylibs`，生成 `pydantic_core._pydantic_core.framework` |

## 4. 未验证 / 下一步

- ❌ 完整 backend（SQLAlchemy 全量、chromadb、fastembed、PyMuPDF、lxml、sherpa-onnx、
  soundfile、cryptography 等）尚未接入 iOS。
- ❌ 真机运行、签名/公证、App Store。
- ❌ Capacitor iOS 接入、真实前端 dist、Cookie/CSRF/Origin 全链路、SSE 长连接稳定性。
- ❌ 冷启动/内存/性能测量、后台与内存回收。
- 下一步：
  1. 看 `ios/wheels/` 的 cibuildwheel 自建 pydantic-core 结果；
  2. 为 `backend/src` 增加 `is_ios()` / `ZHISHI_IOS_DATA` / `frontend_dist_dir` 分支，
     用 `server.py` 同源托管真实前端，再逐项引入 backend 依赖（先 SQLAlchemy/cryptography/PyYAML）。
