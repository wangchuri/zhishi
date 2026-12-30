# Phase 5 验收记录：真实 backend 导入探测（src.main）

日期：2026-12-24
CI：[iOS FastAPI Runtime PoC #51572982759](https://github.com/wangchuri/zhishi/actions/runs/51572982759)（成功）
分支：`feat/ios-runtime-poc`，提交 `09a344b`

> 本阶段只验证：在 iOS 模拟器的内嵌 CPython 中，`import src.main` 的完整
> import 链是否成功，以及 iOS 数据/前端路径是否走对。
> **还没有把真实 backend 的 71 条路由挂到 iOS 本地服务器上**，也还没有托管真实前端。

## 1. 平台路径改造

`backend/src/core/paths.py` 新增：

- `is_ios()`：`ZHISHI_IOS=1` 或 `sys.platform == "ios"`；
- `is_mobile()`：Android 或 iOS；
- `runtime_dir()`：iOS 返回 `ZHISHI_IOS_DATA`（Application Support），不写 App Bundle；
- `frontend_dist_dir()`：iOS / Android 返回只读资源根 `web/`。

新增单测 `backend/tests/test_ios_paths.py`（4 passed，Windows 本地执行）：

- iOS 数据目录来自 Application Support，且不等于资源根；
- iOS 前端目录为 `resource_dir()/web`；
- Android / 桌面既有行为不变。

## 2. 真实 backend 导入

iOS 模拟器请求 `GET /api/backend-import`，返回：

```json
{
  "ok": true,
  "platform": "ios",
  "python": "3.13.18",
  "is_ios": true,
  "routes": 71,
  "runtime_dir": ".../Library/Application Support/ZhishiRuntimePoC",
  "frontend_dist_dir": ".../FastAPIPoC.app/fastapi_app/web",
  "data_dir": ".../Library/Application Support/ZhishiRuntimePoC",
  "sqlalchemy": "2.0.49",
  "numpy": "2.4.6",
  "cryptography": "48.0.0",
  "elapsed_ms": 27213.0
}
```

- CI 输出：`backend import ok: 71 routes; sqlalchemy 2.0.49 numpy 2.4.6`。
- 同一 import 在本机 Windows + 匹配依赖上也是 71 routes（逻辑层预检）。
- **首次 import 约 27.2 秒**（模拟器，Debug；首次编译/加载大量 .py 与 frameworks），
  这是后续性能优化的重点；不能把 27 秒当作最终冷启动指标。
- ARM64 设备 unsigned 编译也成功（包含同一套 backend 依赖）。

## 3. 本轮新增的 iOS 原生依赖

| 依赖 | iOS 版本 | 来源 | 说明 |
|---|---|---|---|
| pydantic-core | 2.50.5 | 自建 cibuildwheel wheel | Phase 3 已用 |
| SQLAlchemy | 2.0.49 | PySwift mobile wheel | 桌面/本地是 2.0.25；需回归差异 |
| greenlet | 3.5.1 | PySwift mobile wheel | SQLAlchemy 依赖 |
| numpy | 2.4.6 | PySwift mobile wheel | 桌面本地 2.3.5 |
| cryptography | 48.0.0 | PySwift mobile wheel | 桌面本地 49.0.0 |
| cffi | 2.0.0 | PySwift mobile wheel | cryptography 依赖 |
| MarkupSafe | 3.0.4 | PyPI cp313 iOS wheel | Jinja2 依赖 |
| PyYAML | 6.0.5 | PyPI sdist 纯 Python 复制 | 无 iOS wheel；复制 `lib/yaml`，不编译 `_yaml` |
| httpx / requests / Jinja2 / Tina / Rich / pydantic-settings / python-dotenv / pycparser | 见 requirements | 纯 Python Wheel | 版本固定 |

- 所有原生 wheel 的版本/文件名/URL/SHA256 记录在 `ios/wheels/native_lock.json`；
  `ios/runtime-poc/scripts/prepare_backend_deps.py` 逐文件校验。
- 安装到 `fastapi_app_packages/{ios-simulator,ios-device}` 两个切片；
  模拟器与真机 ABI 不混用。
- `pip install --target --no-deps --only-binary=:all: --platform ios_15_0_... --abi cp313 --abi abi3`；
  ios_13_0 的兼容 wheel 可被 ios_15_0 接受。
- 原生 `.so` 经 Python-Apple-support `install_site_packages` → `process_dylibs`
  转为 framework；模拟器/真机构建均成功。

### 3.1 版本偏差（必须在完整接入前处理/验证）

- SQLAlchemy 2.0.49 vs 桌面 2.0.25；
- numpy 2.4.6 vs 桌面 2.3.5；
- cryptography 48.0.0 vs 桌面 49.0.0。

本轮只验证 import；这些偏差是否需要对齐，要在接入真实 API 后按测试结果决定，
不能静默忽略。

## 4. 复现

```bash
# 1) 安装 backend 依赖切片 + 复制 backend/src、prompts、skills、official_plugins
python3 ios/runtime-poc/scripts/prepare_backend_deps.py
# 2) 构建/运行 FastAPIPoC；请求
curl http://127.0.0.1:17777/api/backend-import
```

`fastapi_app/src`、`fastapi_app/prompts` 等为构建期生成，已在 `.gitignore` 中忽略。

## 5. 未验证 / 下一步

- ❌ 把 `src.main:app` 作为 iOS 本地 HTTP 服务实际挂载并请求真实 API；
- ❌ 真实前端 `dist`（需构建并放进 `fastapi_app/web`）；
- ❌ 登录/Cookie/CORS/Origin/CSRF、文件上传到真实业务、SSE 真实接口；
- ❌ SQLite 业务表初始化、迁移、用户资料/模型缓存路径、同步；
- ❌ 惰性依赖的真实调用：`lxml`（DOCX）、PyMuPDF、PDFBox/PDFKit、`onnxruntime`、
  `tokenizers`、`chromadb`、`fastembed`、`sherpa-onnx`、`soundfile`、`fsrs`、`pdfminer` 等；
- ❌ 真机运行、签名/公证、App Store；后台/内存/性能。

下一步：新增 `ios_server.py`，复用 `android-probe/app/src/main/python/server.py`
的环境准备方式，挂载真实 `src.main:app`，把前端 dist 复制进 `fastapi_app/web`，
再逐项跑真实接口；同时记录 27 秒 import 的优化空间（bytecode、懒加载、依赖拆分）。
