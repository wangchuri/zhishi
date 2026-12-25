# iOS 本地 Python 运行时：依赖兼容性报告（Phase 1）

> 范围：当前 `preview` 的 `backend/requirements.txt`、`android-probe/app/build.gradle`、
> `android-probe/` 与 `backend/src/` 的实际调用。
> 本报告是 Phase 1 静态分析 + PyPI 元数据核对结果；**不等于 iOS 真机验证通过**。
> 2026-12-24。

## 1. 结论摘要

- **Python 运行时可用**：采用 BeeWare `Python-Apple-support` `3.13-b20`
  （CPython 3.13.18，含 `Python.xcframework`，支持 iOS arm64 真机 +
  arm64/x86_64 模拟器），与 Android Chaquopy 的 Python 3.13 主版本一致。
- **Phase 2 标准库 HTTP PoC 可独立验证**：不依赖第三方包，只用
  `asyncio / threading / socket / sqlite3 / ssl / hashlib / json / pathlib`。
- **FastAPI 最小栈已可在 iOS 上运行**：Phase 3 用**自建**
  `pydantic_core 2.50.5` iOS wheel + `pydantic 2.14.4` 跑通 FastAPI/Uvicorn/
  Pydantic v2/上传/SSE/HTTPS/SQLite（模拟器，见 PHASE3_ACCEPTANCE.md），
  与桌面/backend 版本对齐。构建方式：cibuildwheel 4.4.0 + Rust 1.100.1。
- **完整 backend 仍有导入/打包阻塞**：`lxml`、`PyMuPDF`、`onnxruntime`、
  `tokenizers`、`chromadb`、`fastembed`、`sherpa-onnx`、`soundfile` 没有核对到
  现成 iOS Wheel；`cryptography`、`numpy`、`greenlet`、`sqlalchemy`、`cffi`
  在 PySwift 索引有 iOS wheel（尚未逐个实测）。
- **Android 与当前 backend 的依赖并不一致**：Android `build.gradle` 使用
  FastAPI 0.109 / Pydantic 1.10，而当前 `backend/requirements.txt` 使用
  FastAPI 0.165 / Pydantic ≥2.12（代码中已有 `ConfigDict`、`model_dump`）。
  **不能直接照抄 Android 锁版本作为 iOS 方案**，需要单独确定 iOS 依赖基线。
- **原生能力的可行路线**：参考 Android 的“Python 控业务 + 原生桥”模式：
  - ONNX Runtime：iOS 原生 SDK + Swift/ObjC 桥（对应 Android `OnnxEmbedder.kt`）；
  - PDF 图片/版面：iOS PDFKit/CoreGraphics + Swift/ObjC 桥（对应 Android `PdfImageExtractor.kt`）；
  - ASR：`sherpa-onnx` iOS 原生/自建 XCFramework，或明确的产品降级方案；
  - 其余纯 Python 业务代码尽量不改。

## 2. 运行时与现有平台

| 项 | Android 现状 | iOS 目标 | 结论 |
|---|---|---|---|
| Python | 3.13（Chaquopy 17.1.0） | 3.13.18（Python-Apple-support 3.13-b20） | 主版本一致 |
| 解释器嵌入 | Chaquopy（gradle 插件） | `Python.xcframework` + `PyConfig` C API | 需独立 Runtime 模块 |
| WebView | Android 原生 `WebView` + 本地 17777 | WKWebView（后续接 Capacitor/iOS 壳） | Phase 2 用原生 WKWebView 验证 |
| 后端入口 | `android-probe/app/src/main/python/server.py` | 新增 iOS server 入口；复用 `src.main:app` | Phase 3 前先不引入业务 |
| 前端产物 | 由 Python 后端托管，同源加载 | 同样由本地 Python 后端托管，同源加载 | 优先复用，避免 CORS/Cookie 变化 |
| 监听地址 | `127.0.0.1:17777` | `127.0.0.1:17777` | 禁止 `0.0.0.0` |
| 数据目录 | Chaquopy 私有目录 `ANDROID_PRIVATE` | Application Support | 不得写 App Bundle |
| 内存控制 | Chaquopy/ONNX/PDFBox 限制 | 按 iOS 实测调整 | 目标约 300MB 是参考，不是硬限制 |

### 2.1 关键平台差异

- `backend/src/core/paths.py` 目前只有 `is_android()` / `is_frozen()`；
  iOS 需要 `is_ios()`、`ZHISHI_IOS_DATA`、`frontend_dist_dir()` 的 iOS 分支。
- `backend/src/core/device_info.py`、`zhixu_client.py` 目前识别
  `android / web / desktop`；iOS 需要 `ios` 类型并保持服务端契约兼容。
- `backend/src/services/parser.py`、`rag.py` 的 Android 分支通过
  `embedder.py`（Chaquopy `jclass`）调用 Kotlin；iOS 需要等价的
  `ios_bridge`（CPython C 扩展 / C 函数）或先在 Python 侧做平台回退。
- `backend/src/plugins/external.py` 的 `ALLOWED_PLATFORMS` 当前只有
  `android/desktop`；iOS 需要单独决定是否允许外部插件。
- 认证：当前 CORS 放行 loopback / capacitor origin；同源本地 HTTP 下
  Cookie、Origin 校验和 SSE 可沿用。**不要关闭 Origin/CSRF 校验**。

## 3. 直接依赖分类

> 依据：`backend/requirements.txt` 的 24 个直接依赖；PyPI 最新版本文件
> 元数据查询（2026-12-24）；本机已安装包中实际 `.pyd` 文件。
> “iOS Wheel”只统计文件名含 `ios` 的 Wheel；没有 Wheel 不等于绝对不能构建，
> 但需要交叉编译或原生桥。

| 依赖 | 版本（requirements） | 分类 | 依据 / 建议 |
|---|---|---|---|
| fastapi | 0.165.1 | A | 纯 Python；依赖 pydantic、starlette |
| uvicorn | 0.54.0 | A | 纯 Python；用 `workers=1, loop=asyncio, http=h11, reload=False` |
| sqlalchemy | 2.0.25 | B | Phase 5 用 PySwift **2.0.49** iOS wheel 跑通真实 `src.main` 导入（模拟器）；与桌面 2.0.25 有偏差，需回归 |
| pydantic | ≥2.12 | B | 本身纯 Python；iOS 用 `pydantic==2.14.4` + **自建** `pydantic-core==2.50.5` iOS wheel 已跑通（Phase 3），与桌面/backend 对齐 |
| pydantic-settings | ≥2.2.1 | A | 纯 Python；依赖 pydantic |
| python-dotenv | 1.0.1 | A | 纯 Python |
| PyYAML | ≥6.0.3 | A | 无 iOS wheel；Phase 5 用 PyPI sdist 的纯 Python `lib/yaml` 复制（6.0.5），未编译 `_yaml`，导入验证通过 |
| jinja2 | ≥3.1.0 | A | 纯 Python；依赖 MarkupSafe |
| python-multipart | 0.0.6 | A | 纯 Python |
| requests | 2.31.0 | A | 纯 Python |
| httpx | 0.27.0 | A | 纯 Python；SSE/HTTP 客户端 |
| cryptography | ≥41.0 | B | Phase 5 用 PySwift **48.0.0** cp313 abi3 iOS wheel 跑通导入（模拟器）；桌面 49.0.0，版本需对齐/回归 |
| pymupdf | ≥1.24.0 | C/D | C/MuPDF；无 iOS Wheel；Android 用 pdfminer/PDFBox；iOS 文本用 pdfminer，PDF 图片用 pypdf 纯 Python 降级（非 PDFKit） |
| pdfplumber | ≥0.11.0 | B | 纯 Python + Pillow/pdfminer；本轮未直接使用；iOS 用 pdfminer.six |
| pypdf | 6.16.1 | A | 纯 Python；iOS PDF 图片降级提取（JPEG/8-bit raw → PNG）；限制见 PHASE5 1.8 |
| python-docx | 1.2.0 | A/C | 纯 Python；**已打包**，依赖 lxml 6.1.3（Flet cp313 iOS wheel）；iOS 段落/标题/表格可用；stdlib fallback 仅导入失败时保留；DOCX 图片/复杂排版未支持 |
| Pillow | ≥10.0.0 | B | PyPI **已有 cp313 iOS arm64/iphonesimulator Wheel**（13.0.0） |
| chromadb | ≥0.5.0 | C/D | 含 Rust 扩展、onnxruntime、tokenizers 等；Android 已改为原生 ONNX + FTS5；iOS 当前明确退回 FTS5 关键词（`_pick_mobile_store`），语义检索待 ONNX 桥接 |
| fastembed | ≥0.4.0 | C/D | onnxruntime + tokenizers + numpy；无 iOS Wheel；Android 未使用 |
| tina-python | 0.7.4 | A | 纯 Python；依赖 httpx/python-dotenv |
| sherpa-onnx | 2.0.4 | C/D | C++ 原生；无 iOS Python Wheel；Android 当前未安装；ASR 需原生桥或明确降级 |
| soundfile | 0.14.0 | C/D | cffi + libsndfile；无 iOS Wheel；可评估 AVFoundation/原生桥 |
| fsrs | 6.3.4 | A | 本机安装未见原生 `.so/.pyd`；按纯 Python 处理，仍需 iOS 实测 |

### 3.1 关键传递依赖

| 依赖 | 来源 | 分类 | 说明 |
|---|---|---|---|
| pydantic-core | pydantic | B | PyPI 无 iOS Wheel；**2.50.5 已由 cibuildwheel 自建** cp313 x86_64 simulator + arm64 device wheel（Phase 3 已用）；早期 PySwift 2.46.4 fallback 保留记录 |
| starlette | fastapi | A | 纯 Python |
| anyio | fastapi/httpx | A | 纯 Python |
| h11 | uvicorn | A | 纯 Python（优先 http=h11） |
| greenlet | sqlalchemy | B | PySwift 3.5.1 iOS wheel 已随 Phase 5 导入验证；模拟器/真机切片固定 |
| MarkupSafe | jinja2 | B | PyPI cp313 iOS 3.0.4 wheel；Phase 5 导入验证 |
| lxml | python-docx | A | **已打包 lxml 6.1.3**（Flet 索引 cp313 iOS：x86_64 sim + arm64 device，SHA256 固定）；导入失败时 DOCX 退回 stdlib fallback |
| numpy | chromadb/fastembed/OnnxVectorStore/ASR | B | Phase 5 用 PySwift **2.4.6** cp313 iOS wheel 跑通真实 backend 导入（模拟器）；桌面 2.3.5；2026-12-25 起 `rag`/`asr` 懒加载，iOS FTS-only 启动不加载（`numpy_loaded=false`） |
| onnxruntime | chromadb/fastembed | C/D | PyPI/PySwift 均无 iOS Python Wheel；iOS 原生 ONNX Runtime 可行 |
| tokenizers | fastembed | C | Rust；无 iOS Wheel |
| chromadb-rust-bindings | chromadb | C | Rust；无 iOS Wheel |
| cffi / pycparser | cryptography/pdfminer | B | cffi 2.0.0 PySwift iOS wheel + pycparser 纯 Python；Phase 5 导入验证；PyPI cffi 2.1.1 暂无 x86_64 模拟器 wheel |
| orjson / hnswlib / posthog / opentelemetry 等 | chromadb 传递 | C/E | 需按实际安装树逐个核对；Android 已通过不安装 chromadb 避开 |

## 4. 与 Android 的差异（需要决策）

`android-probe/app/build.gradle` 当前 pip 列表与 `backend/requirements.txt` 明显不同：

| 项 | Android build.gradle | 当前 backend requirements |
|---|---|---|
| fastapi | 0.109.0 | 0.165.1 |
| uvicorn | 0.27.0 | 0.54.0 |
| pydantic | **1.10.17** | **≥2.12** |
| sqlalchemy | 2.0.36 | 2.0.25 |
| 原生扩展 | 未装 pydantic-core / cryptography / pymupdf / chromadb / fastembed / onnxruntime / sherpa-onnx | 安装多项 |
| PDF | pdfminer.six + PDFBox | PyMuPDF + pdfplumber + pdfminer |
| 检索 | Kotlin ONNX + SQLite FTS5 | chromadb + fastembed |

当前 `backend/src/schemas/ai.py` 直接 `from pydantic import ConfigDict`，`api/chat.py`
等使用 `model_dump()`，因此 **Pydantic 1.10 与当前 backend 代码不兼容**。
iOS 不能假设“Android 的锁版本可以直接拿来用”；Phase 3 前需二选一：

1. **升级/保持 Pydantic v2，交叉编译 `pydantic-core`（推荐，保持当前业务代码）**；
2. 以 Android 的纯 Python Pydantic v1 为基线，但要同时调整当前 backend 代码并验证 Android/桌面，属于额外业务改动。

在未完成 Phase 3 依赖构建前，**不得把 Pydantic v2 业务代码直接装入 iOS**，也不得静默删除 Pydantic 模型校验。

## 5. 原生能力的映射建议

| 现有能力 | Android 实现 | iOS 建议 |
|---|---|---|
| ONNX 嵌入 | `OnnxEmbedder.kt` + `embedder.py`（Chaquopy） | ONNX Runtime iOS 原生 SDK + Swift/ObjC 桥；Python 通过 C 扩展/桥调用 |
| PDF 文本 | `pdfminer.six`（Android 分支） | 保留 pdfminer.six；可选 PDFKit 提取 |
| PDF 图片/版面 | `PdfImageExtractor.kt` + PDFBox | PDFKit/CoreGraphics 原生提取，暴露同样 JSON 结构给 Python |
| 向量检索 | `OnnxVectorStore` + SQLite FTS5 | 首选同一 FTS5 + 原生 ONNX 桥；若 FTS5 不可用需验证 Python sqlite3 编译选项 |
| ASR | 当前 Android 未装 sherpa-onnx | 需单独验证 sherpa-onnx iOS 原生；若不可用，应明确产品降级并登记，不能静默删功能 |
| 文档解析（MinerU） | Android 上不启用 MinerU | 保留现有 `mineru` 平台分支，云端 OCR 可继续走 zhixu 网关 |
| 安全/Ed25519 | cryptography（Android 未装） | 若 iOS 保留插件市场验签，需交叉编译 cryptography 或使用原生 CryptoKit 桥（接口需验证） |

## 5.1 PySwift / BeeWare 移动端 Wheel 索引核对（2026-12-24）

除 PyPI 外，核对了 `https://pypi.anaconda.org/pyswift/simple`（Anaconda `PySwift` channel）：

已找到 cp313 iOS wheel：

- `pydantic_core` 2.46.4（arm64 device / arm64 simulator / x86_64 simulator）——早期 fallback（自建 2.50.5 前）
- `cryptography` 48.0.0（abi3 iOS）——未实测
- `numpy` 2.4.x（cp313/cp314）——未实测
- `greenlet` 3.5.x、`sqlalchemy` 2.0.49、`cffi` 2.0.0——未实测

未找到 iOS wheel：`lxml`、`pymupdf`、`onnxruntime`、`tokenizers`、`chromadb`、
`fastembed`、`sherpa-onnx`、`soundfile`、`pyyaml`。

因此 Python 业务层的大部分依赖已有可达路线，但完整 backend 仍需逐项实测，
尤其不能假设 `onnxruntime` / `sherpa-onnx` 能通过 Python binding 直接工作。

## 5.2 Phase 5 导入探测结果（2026-12-24）

真实 `import src.main` 已在 iOS 模拟器成功：**71 条路由**；SQLAlchemy 2.0.49 /
numpy 2.4.6 / cryptography 48.0.0；`is_ios=true`，数据目录在 Application Support，
前端资源目录指向 App Bundle 内 `web/`。首次 import 约 27 秒（Debug 模拟器）。
详见 [PHASE5_IMPORT_PROBE.md](./PHASE5_IMPORT_PROBE.md)。
**注意：目前只验证 import，真实 71 条路由尚未挂载到 iOS 本地服务器，真实前端未托管。**

## 5.3 真实业务与降级（2026-12-24）

- English 复习（decks/add/next/grade）已在 iOS 真实 backend 跑通，`fsrs 6.3.4` + SQLite。
- `rag`：iOS 明确退回 FTS5 关键词检索（有 warning），语义检索待 ONNX 桥；Android 行为不变。
- PDF：iOS 文本走 `pdfminer.six 20260107`（与 Android 相同分支）；PDF 内嵌图片在 iOS 明确降级为空并 warning（PDFKit 桥待做）；`pypdf 6.16.1` 已加入。
- 详见 [PHASE5_BUSINESS_ACCEPTANCE.md](./PHASE5_BUSINESS_ACCEPTANCE.md)。

## 6. Phase 2 结论与下一步

- **已验证（CI run `51536898048`，2026-12-24）**：Python 3.13.18 在 iPhone 16 Pro /
  iOS 18.5 模拟器启动；8 个标准库模块全部 `ok`；WKWebView 加载本地 HTTP 页面并
  回写 `webview_loaded=true`；ARM64 设备 unsigned 编译通过。
  详见 [PHASE2_ACCEPTANCE.md](./PHASE2_ACCEPTANCE.md)。
- **运行时实测注意点**：
  - `PyConfig.module_search_paths` 的插入在本次 iOS 环境未进入 `sys.path`；
    初始化后用 `PySys_GetObject("path")` + `PyList_Insert` 显式加入 `app/` 才可导入 `server`。
  - Python stdout/stderr 接管到日志管道后，日志实现不可再写 stderr/NSLog，
    否则会形成“日志→管道→日志”回环；使用 `os_log` + 文件。
  - Python-Apple-support `utils.sh` 的 `$ARCHS` 只接受单架构；模拟器构建按宿主架构，
    设备构建 `ARCHS=arm64`；无签名 CI 需给 `EXPANDED_CODE_SIGN_IDENTITY*` 补 ad-hoc 默认值。
- **Phase 3 已完成最小验证**：FastAPI 0.165.1 + Starlette 1.11.2 + Pydantic 2.14.4 +
  **自建** pydantic-core 2.50.5 + Uvicorn 0.54.0 在模拟器跑通；上传、SSE、HTTPS 证书校验、
  SQLite、WKWebView 均通过；ARM64 设备切片可编译（run 51548222230）。
  详见 [PHASE3_ACCEPTANCE.md](./PHASE3_ACCEPTANCE.md)。未接入完整 backend。
- **尚未验证**：真机 ARM64 运行、App Store 签名/公证、iOS 后台/内存回收、
  WKWebView 文件上传、Cookie/SSE、插件和外部插件平台策略。
