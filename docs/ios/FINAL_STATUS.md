# iOS 本地 Python 运行时：最终验收状态

日期：2026-12-25
分支：`feat/ios-runtime-poc`
代码验证基线：`fbf95bd`（CI 成功 run `51773747664`）；本文件与后续文档提交在其后
PR：[#22](https://github.com/wangchuri/zhishi/pull/22)（Draft）

> 结论：**iOS 模拟器上的本地 Python 运行时、真实 FastAPI/前端/业务/上传/生命周期链路已实现并经 macOS CI 验证**；
> 真机/签名/IPA、Capacitor iOS 正式工程、ONNX 语义检索/ASR 等仍未完成，详见下方「未验证」。
> 本文只陈述已有证据，不把模拟器结果外推到真机。

## 1. 已交付的运行时与集成

| 项 | 现状 | 证据 |
|---|---|---|
| CPython | 3.13.18（BeeWare Python-Apple-support 3.13-b20，SHA256 固定） | Phase 2/3 CI |
| Xcode 工程 | XcodeGen 2.49.1 生成；Xcode 16.4；iOS 18.6 模拟器（x86_64）+ ARM64 设备编译 | 各 CI |
| 网络 | 仅 loopback：backend `127.0.0.1:17777`；stdlib bootstrap 静态/代理 `127.0.0.1:17778`；ATS `NSAllowsLocalNetworking`；无 subprocess、无多 worker/reload | `ios_server.py` / `ios_boot.py` / Info.plist |
| 首屏优先 | 先启动 stdlib bootstrap 提供真实 SPA；backend 继续后台 import；`/api` 请求等待并代理；AppDelegate 等 `/boot` 即显示画面 | run `51720034184`：首屏 7.83s，backend 14.56s ready |
| 按需加载 | `rag`/`asr` numpy 代理；`kb`/`parse` 路由与 KB 初始化按需；`questions`/`chat`/`tutor`/`companion`/`quiz`/`study-plan`/`learning`/`onboarding` 路由按需 | run `51773747664`：`numpy_loaded=false`；host import 5.3→1.52s；iOS 单次 10–25s 波动 |
| FastAPI 栈 | FastAPI 0.165.1、Starlette 1.11.2、Pydantic 2.14.4、pydantic-core 2.50.5、Uvicorn 0.54.0 | Phase 3 / server run |
| 真实 backend | `from src.main import app`，73 routes；启动/健康/静态前端 | run `51579947506` 起 |
| 真实前端 | `frontend/dist` 由 CI 构建并打进 App bundle；WKWebView 加载真实 `/`、`/login`、assets | server run + `ZHISHI_POC_WEBVIEW_LOADED` |
| 数据路径 | `is_ios()`、`ZHISHI_IOS_DATA`（Application Support）、`web/` 路径 | `test_ios_paths.py` + iOS 实测 |
| 依赖 | 每 slice 7 个原生 wheel（SQLAlchemy/greenlet/numpy/cryptography/cffi/MarkupSafe/**lxml**）+ 自建 pydantic-core；PyYAML 纯拷贝；python-docx 纯 Python | `native_lock.json` / run `51636023728` |
| iOS 生命周期 | background/foreground、模拟器内存警告、WebContent 终止恢复 | run `51609048004`、`51612561196`、`51636023728` |

## 2. 已验证的真实业务/文件路径

均在真实 `src.main:app` + 登录 Cookie 上通过（模拟器）：

- auth setup / HttpOnly Cookie / 未登录 401 / 跨站 Origin 403 / 登录后 CSRF 保护；
- English：创建牌组 → 添加卡片 → `review/next` → `review/grade good`（FSRS `next_due`）→ `decks total=1`；
- KB：`collections`（`default-study`）、`documents`；
- 文件上传：
  - TXT → 200 completed，content 回读；
  - 文本 PDF → 200，分段 completed，pdfminer 文本；
  - DOCX → 200 completed，2 段（Heading + 正文 + 表格 Markdown）；**lxml 6.1.3 + python-docx 1.2.0 已打包**，导入失败才回退 stdlib；
  - 带图 PDF → 200，2 张图（JPEG + PNG）经 **pypdf 纯 Python** 提取、入库、`/images` 可查可下载；
- iOS 降级路径（有文档/日志，不静默）：
  - RAG：Android ONNX→FTS5；iOS 目前 **FTS5 关键词**（ONNX 语义检索未接入）；
  - PDF 图片：pypdf 支持 DCTDecode / 8-bit Gray/RGB/CMYK；JPX/JBIG2/Indexed/非 8-bit 跳过并 warning；非 PDFKit、y=0、无 alpha/色彩管理；
  - DOCX：lxml/python-docx 段落/标题/表格；图片/页眉页脚/复杂排版未支持；stdlib fallback 保留。

## 3. 性能/生命周期实测摘要（模拟器，非真机）

- 首屏（`ios_boot` + AppDelegate `/boot` 优先）：成功 run 实测 **5.84 / 7.83 / 9.62 / 22.61s**
  （另有一次异常 73.85s）；依赖 API 的数据仍需等待代理；真机未测；
- backend ready/import：lazy numpy run 10.28s/14.56s；lazy KB/parse 18.5–18.8s/41–46s；lazy LLM 路由 25.1s/34.8s；
  **iOS 单次结果高度波动，不能宣称优化改善**；host import 5.3→1.52s 是稳定证据；需固定 A/B；
- 旧路径（等 backend ready 再加载）：Release+预热首屏约 19.6–62.3s（极端 128s），backend import 14.6–32.1s；
  显著波动，**无稳定 SLA**；
- WKWebView 启动 gap：无预热约 41s；预热后 Debug 约 7.8s、Release 约 0.75–1.17s（波动）；页面 DCL 约 1–6s；
- 生命周期：真实 background/foreground（经 Settings）、CoreSimulator 内存警告、WebContent 终止后恢复均通过；
  WebContent 恢复约 1.9–99s，波动大；Python 始终只初始化 1 次；
- 内存：初始 ru_maxrss ≈187–218MB（KB lazy 后；2025-12-25 新观测 187–204MB）；DOCX 后 ≈255–276MB；
  `ps` 约 App 250–263MB + WebContent 106–216MB + Networking 38–48MB + GPU 29–56MB ≈ **541–583MB**
  （单次采样，不是 Instruments 峰值）；
- pyc 预编译：`backend_import` 未稳定改善，需固定镜像/缓存做 A/B；150s 健康检查只是容错。

## 4. 回归与 CI

- 主机后端全量：`1318 passed, 1 skipped, 26 warnings in 181.62s`（最新一次）；
- iOS 专项：`test_ios_paths.py` + `test_ios_native_fallbacks.py` = **9 passed**；
- 前端 `npm ci && npm run build` 在 CI 中成功；
- 已知抖动/未定位：
  - 一次后端全量重跑在 `test_gateway_client` 前 5 例失败；单文件 39 passed、再次全量通过；未定位；
  - 一次 background 测试未在 15s 内观测到事件；放宽等待并在中途重拉起 Settings 后通过；存在环境时序抖动；
- **Android Chaquopy probe APK 构建已通过**（2026-12-25，run `51777334517`，136MB），说明共享 backend
  lazy 改造可打入 APK；但**未安装/运行、未测 Android 启动耗时**；desktop 打包仍未运行。
- 主机 fresh import 3 次：1.915s / 1.570s / 1.522s（routes=61；kb/numpy/core.llm 不加载）。

主要成功 CI：

| 内容 | run |
|---|---|
| Phase 2 stdlib HTTP + WKWebView | `51538943842`（回归 `51579947232`） |
| Phase 3 FastAPI/Pydantic v2 | `51548222230` |
| 真实 backend + 前端 | `51579947506` |
| English/KB 业务 | `51584336631` |
| TXT/PDF 上传 | `51589148548` |
| DOCX stdlib 回退 | `51615146761` |
| 带图 PDF（pypdf） | `51618658072` |
| Phase 7 计时/预编译/生命周期 | `51592292005`、`51596361740`、`51600314147`、`51603295323`、`51606456561`、`51609048004`、`51612561196` |
| lxml + python-docx + 全量回归 | `51636023728` |
| 首屏优先 bootstrap + 全量回归 | `51712700464` |
| lazy numpy + 首屏优先 + 全量回归 | `51720034184` |
| lazy KB/parse + 全量回归 | `51725719355` |
| lazy LLM/agent 路由 + 全量回归 | **`51773747664`** |
| Android Chaquopy probe APK 构建（共享 backend） | `51777334517`（成功，136MB；未运行） |

## 5. 未验证 / 未完成（不能宣称）

- ❌ 物理 ARM64 真机运行、签名/公证、IPA/App Store；
- ❌ Capacitor iOS 正式工程（当前是原生 WKWebView PoC / BackendServerPoC target）；
- ❌ 真实前端 UI 点击全流程（目前是真实首页加载 + 真实 HTTP 业务接口 + WKWebView timing）；
- ❌ 真机 iPhone XR 运行（步骤见 [XR_DEVICE.md](./XR_DEVICE.md)）；真机首屏/内存/生命周期未测；
- ❌ bootstrap `/api` 代理的 SSE 长连接验证；`/api` 之外的路径代理；
- ❌ 云端登录/同步/AI、真实 SSE/聊天、插件市场/外部插件；
- ❌ ONNX 语义检索（iOS 仍 FTS5）、ASR（sherpa-onnx/soundfile 未打包）、模型推理；
- ❌ DOCX 图片/页眉页脚/复杂排版；PDF 图片的 JPX/JBIG2/Indexed/非 8-bit/alpha/y 定位/PDFKit；
- ❌ 真机真实内存压力/jetsam、后台被系统终止后的完整冷恢复、Instruments 峰值；
- ❌ 稳定性能基线/固定环境多轮 A/B、内存优化、SSE 长连接/HTTP 延迟；
- ❌ `_current_platform()`：iOS 仍默认 `desktop`；云端是否接受 `ios` 未核对；外部插件平台过滤仍是 android/desktop；
- ❌ Android Gradle/APK 与 desktop 实际构建；
- ❌ 已知测试抖动根因（gateway 5 例、background 时序）。

## 6. 建议下一步

1. 若目标是生产发布：先做 Capacitor iOS 正式工程、真机/签名/TestFlight、真机生命周期与 Instruments；
2. 若目标是功能完整：ONNX 语义检索（onnxruntime/tokenizers iOS wheel 已确认存在于 Flet 索引）、
   ASR（sherpa-onnx/soundfile iOS wheel 已确认存在）、PDFKit/更多 PDF 编码、DOCX 图片；
3. 性能：固定模拟器镜像/缓存的多轮 Release A/B，拆分主线程/WebView 启动与 DOCX 内存峰值；
4. 兼容性：补 Android Gradle/APK 与 desktop 打包 CI，处理 `_current_platform` 云契约；
5. 测试：把后端全量测试与 iOS 单测纳入固定 CI，定位 gateway/background 抖动。

## 6.1 首屏优先（2026-12-25）

- 新增 `ios_boot.py`：stdlib 静态服务器 + `/boot` + 合成 `/health` + `/api` 代理（等待 backend、Host 改写以保持同源）；
- AppDelegate 等 `/boot` 即加载真实前端；真 backend 在后台继续启动并单独记录 health；
- 实测首屏 **5.84–7.83s**，backend 就绪 **14.56s**（run 51720034184，lazy numpy）；
- 这是“先画面”；数据仍要等 backend。更细的 backend import/路由按需拆分尚未做。

## 7. 文档索引

- [README](./README.md)
- [依赖兼容性](./DEPENDENCY_COMPATIBILITY.md)
- [Phase 2](./PHASE2_ACCEPTANCE.md)、[Phase 3](./PHASE3_ACCEPTANCE.md)
- [Phase 5 导入探针](./PHASE5_IMPORT_PROBE.md)、[真实 backend/前端](./PHASE5_SERVER_ACCEPTANCE.md)、[业务/上传](./PHASE5_BUSINESS_ACCEPTANCE.md)
- [Phase 7 性能/生命周期](./PHASE7_PERFORMANCE_LIFECYCLE.md)
- [iPhone XR 真机部署](./XR_DEVICE.md)
- [回归记录](./REGRESSION.md)
