# Phase 5 验收记录：真实业务接口（English 复习 + KB）与 iOS 降级路径

日期：2026-12-24
CI：[iOS Real Backend Server PoC #51636023728](https://github.com/wangchuri/zhishi/actions/runs/51636023728)（成功；lxml+python-docx DOCX、带图 PDF、全生命周期）
前序：[#51618658072](https://github.com/wangchuri/zhishi/actions/runs/51618658072)（PDF 图片）、[#51615146761](https://github.com/wangchuri/zhishi/actions/runs/51615146761)（DOCX stdlib）、[#51589148548](https://github.com/wangchuri/zhishi/actions/runs/51589148548)（TXT/PDF）
分支：`feat/ios-runtime-poc`，提交 `b2e3c4a`
前置：[真实 backend/前端验收](./PHASE5_SERVER_ACCEPTANCE.md)（run 51579947506）

## 1. 真实业务接口验证

在真实 `src.main:app` 上（同源、带登录 Cookie）：

### 1.1 English 生词本 / FSRS 复习

| 步骤 | 接口 | 预期 |
|---|---|---|
| 创建自定义牌组 | `POST /api/v1/plugins/english/decks` `{"title":"iOS CI Deck"}` | 200 + `deck_id` |
| 添加卡片 | `POST /api/v1/plugins/english/review/add` (`ios`) | 200 |
| 取下一张 | `GET /api/v1/plugins/english/review/next?deck=...` | 200，`card.word == "ios"` |
| 评分 | `POST /api/v1/plugins/english/review/grade` `{"rating":"good"}` | 200，返回 `next_due`（fsrs 排程） |
| 查牌组 | `GET /api/v1/plugins/english/decks` | 自定义牌组 `total == 1` |

- 这一步真实使用了 SQLite + FSRS + 插件存储；证明 English 复习主链路可运行在
  iOS 内嵌 CPython 上。
- 这是 API 层验证，不等同于英语页面 UI 全流程验收。

### 1.2 知识库 / 检索降级（iOS FTS5）

- `GET /api/v1/kb/collections` → 200，包含 `default-study`（默认学习区）；
- `GET /api/v1/kb/documents?page=1&limit=5` → 200，`documents: []`；
- 底层 `rag.chroma_store` 在 iOS 上明确选择 **FTS5 关键词检索**：
  - 新 `_pick_mobile_store()`：Android 保持 ONNX→FTS5；iOS 记录 warning 后走 FTS5；
  - 不使用 chromadb/fastembed/onnxruntime；不是静默删除，日志会明确写
    “iOS 检索：ONNX/Chroma 尚未移植，退回 FTS5 关键词检索”；
  - 语义检索待 iOS ONNX 原生桥接；Android 原行为不变。

### 1.3 PDF 文本 / 图片（iOS 降级）

- PDF 文本：iOS 复用 Android 的 `pdfminer.six` 纯 Python 分支（`_parse_pdf_text_pdfminer`）；`inspect_pdf` / `is_pdf_scanned` 同样走该分支；
- PDF 图片：新增 `pypdf` 纯 Python 提取（`_extract_pdf_images_ios`），不再直接返回空：
  - 支持 DCTDecode(JPEG) 与 8-bit Gray/RGB/CMYK（Flate/无滤镜）原始像素，PNG 由纯 Python zlib 编码；
  - 不支持 JPX/JBIG2/Indexed/非 8-bit 等，会 warning 并计数；`y` 坐标固定 0.0（与 Android 一致）；无 alpha/色彩管理；
  - **不是 PDFKit 桥**，也不支持所有 PDF 编码；不能宣称完整 PDF 图片等价；
- 依赖：`pdfminer.six==20260107`、`pypdf==6.16.1`、`fsrs==6.3.4`（纯 Python）；
- DOCX 完整排版/图片（lxml/python-docx）未支持，纯文本走 stdlib 降级（见 1.7）。

### 1.4 单测

`backend/tests/test_ios_paths.py` + `backend/tests/test_ios_native_fallbacks.py`（Windows 本地）：**8 passed**。

- iOS 数据目录 / 前端目录；
- iOS `rag` 选择 FTS5；
- iOS PDF 用 pdfminer 提取文本、PDF 图片走 pypdf 提取（JPEG/PNG 可解码）；
- iOS DOCX stdlib fallback（含 Markdown 表格）。

## 1.5 实测数据（本轮 CI）

- `/health`：`{"status":"ok","platform":"ios","python":"3.13.18","uptime_seconds":44.1,"routes":73}`；
- English：新增 card `ios`；`review/next` 返回该卡；`grade` 返回 `next_due`；牌组 `total=1`；
- KB：`collections` 含 `default-study`；`documents` 返回空列表 + `total`；
- `ZHISHI_POC_WEBVIEW_LOADED` 出现在 App `runtime.log`；
- 设备 ARM64 unsigned 编译成功。
- 注意：本轮健康就绪时 uptime 44.1s（比上一轮 13.4s 更慢；启动耗时波动大，
  需要专测/优化，不能把 150s 健康检查当作最终方案）。

## 1.6 真实文件上传（TXT + PDF + DOCX）

> 2026-12-24 追加 DOCX：见 1.7。TXT/PDF 首轮验证为 run 51589148548。

本轮 CI（run 51589148548）在真实 backend 上新增：

| 文件 | 结果 |
|---|---|
| `/tmp/ios-upload-note.txt` | `POST /api/v1/kb/upload` → 200，`status=completed`；`/documents/{id}/content` 包含英文与中文原文（本地知识库上传验证） |
| `fixtures/ios-paper.pdf`（1171 字节，2 行文本） | 上传 → 200，初始 `processing`；轮询 `segments` 到 `segment_status=completed`、`total=1`；`content` 完整包含两行文本（pdfminer 分支），`pdf_page_count=1`、`has_raw_file=true` |

- 这一步真实使用了文件上传、PDF 文本提取、文档分段、SQLite 持久化与 FTS5 检索降级路径；
- PDF 内嵌图片：`ios-paper.pdf` 无图；带图 PDF 的 pypdf 提取见 1.8；
- `/health` 本轮 `uptime_seconds=34.8`；设备 ARM64 编译通过。

## 1.7 iOS DOCX：打包 lxml + python-docx（run 51636023728）

2026-12-24 追加：iOS 现在实际打包 **lxml 6.1.3**（Flet 索引 cp313 iOS wheel）
与 **python-docx 1.2.0**（PyPI 纯 Python wheel），不再只依赖 stdlib fallback：

- `native_lock.json` 新增 `lxml-6.1.3`（x86_64 模拟器 + arm64 真机）；每 slice 原生 wheel 从 6 → 7；
- `backend_requirements_ios.txt` 新增 `lxml==6.1.3`、`python-docx==1.2.0`；
- `parse_docx_bytes`：iOS 先尝试 `from docx import Document`，成功则走 python-docx；
  只有导入失败才 warning + 退回 `_parse_docx_stdlib`（显式降级，不静默）；
- python-docx 分支补上 **表格文本**（段落 + Heading + 表格 Markdown；Android/desktop 同步受益）；
- CI 实测 `/health.optional = {"lxml":"6.1.3","docx":"1.2.0"}`，并断言非 unavailable；
  诊断 import 仅由 `ZHISHI_IOS_DIAG_DEPS=1`（CI）启用，正常启动不主动 import lxml/docx；
- 真实上传 `fixtures/ios-sample.docx`（36KB，段落 + 两级标题 + 2x2 表格）：
  - 200 `completed`；`/segments` → completed、`total=2`；
    - `# Zhishi iOS DOCX` + 正文；
    - `## Table sample` + `| Name | Value |` / `| --- | --- |` / `| platform | ios |`；
  - `/content` 返回同样 Markdown，`has_raw_file=true`、`preview_mode=docx`；
- 内存代价：DOCX 解析后 ru_maxrss 约 **276MB**（初始约 214MB；ps App ≈263MB）；
  lxml/python-docx 仅 DOCX 时加载，诊断/上传会使峰值增加约 60MB；
- **仍不支持**：DOCX 内嵌图片、页眉页脚、完整复杂排版/样式还原；stdlib fallback 仍保留；
- 单测：`test_ios_paths.py` + `test_ios_native_fallbacks.py` = **9 passed**。


## 1.8 带图 PDF：pypdf 纯 Python 提取与真实上传（run 51618658072）

- 新增 `_extract_pdf_images_ios`：`pypdf` 遍历页 `/Resources /XObject` 的 `/Image`；
  - `/DCTDecode` 直接取 JPEG 字节；
  - 8-bit Gray/RGB/CMYK 经 `get_data()` + 纯 Python zlib/PNG 编码；
  - 不支持编码/色彩模式 warning 并计数，不静默；
  - 返回 `{page: [{data, ext, width, height, y:0.0}]}`，复用 `_persist_pdf_images`；
- 真实上传 `fixtures/ios-image.pdf`（34KB，含 3 行文本 + 1 张 JPEG + 1 张 PNG）：
  - `POST /api/v1/kb/upload` → 200；
  - `/segments` → completed，`total=1`，正文含：
    `![](images/image_ios-image-pdf-001-1-*.jpg)` 与 `![](images/image_ios-image-pdf-001-2-*.png)`；
  - `GET /documents/{id}/images` → 200，2 张图（jpg + png），page_num=1；
  - 按 `url_path` 下载第一张 → 200（JPEG 文件字节）；
- 注意：仍未接入 PDFKit；JPX/JBIG2/Indexed/非 8-bit、alpha、色彩管理、y 坐标不支持/降级；
  文本 + 图片顺序在原页末尾追加（与 Android/桌面行为一致）。


## 2. 仍未验证 / 不能宣称

- ❌ 物理 ARM64 真机运行、签名/公证/App Store；
- ❌ 真实 SSE/聊天/流式回答、云端登录、AI/OCR/ASR；
- ❌ PDF 图片只支持 pypdf 可解码的编码；DOCX 已打包 lxml+python-docx（段落/标题/表格），但 DOCX 图片、页眉页脚、完整复杂排版仍未支持；
- ❌ 语义检索（iOS ONNX 桥接未做）；
- ❌ 插件市场/外部插件；`external.py` 当前只允许 android/desktop；
- ❌ `_current_platform()` 仍默认 `desktop`，云端契约是否接受 `ios` 未核对；
- ❌ 启动性能（13–38s）、后台/内存/WebView 重建；
- ❌ 英语页面等真实 UI 的全流程点击验收（本轮是 API 层 + 首页加载）。

## 3. 下一步

1. 真实前端主流程自动化（English 复习、KB 导入）与真实业务上传；
2. iOS ONNX 原生桥接 / PDFKit 图片 / DOCX lxml 方案；
3. `_current_platform` 与云端契约；
4. 启动耗时、后台生命周期、内存测量。
