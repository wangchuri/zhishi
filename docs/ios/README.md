# 竹渐 iOS 本地 Python 运行时

> 目标：在 iOS App 内嵌 CPython，运行本地 FastAPI/Uvicorn，通过
> `http://127.0.0.1` 与 WKWebView 同源通信；不依赖远程后端作为正常运行必要条件。

## 当前进度

| 阶段 | 状态 |
|---|---|
| Phase 1 项目分析 / 依赖兼容性报告 | 已完成（静态分析 + PyPI 元数据） |
| Phase 2 最小 CPython + 标准库 HTTP + WKWebView PoC | **已通过 CI**：模拟器运行 + ARM64 编译（run `51536898048`，2026-12-24） |
| Phase 3 FastAPI + Uvicorn | **已通过 CI**：模拟器运行 + ARM64 编译（run `51548222230`，2026-12-24）；使用**自建** pydantic-core 2.50.5 + pydantic 2.14.4（与桌面/backend 对齐） |
| Phase 4 Python 依赖打包 | **部分**：自建 pydantic-core + 7 个原生 wheel/slice（SQLAlchemy/greenlet/numpy/cryptography/cffi/MarkupSafe/lxml）+ python-docx/PyYAML/纯 Python 依赖；ONNX/ASR/模型类原生依赖未打包 |
| Phase 5 接入现有项目 / Capacitor | **真实 backend + 前端 + 业务/上传已通过模拟器**（run `51636023728`：真实 `src.main:app` 73 routes、真实前端、auth/Cookie/CSRF、English 复习/FSRS、KB FTS5 降级、TXT/PDF/DOCX/带图 PDF 上传；lxml 6.1.3 + python-docx 1.2.0 已打包，PDF 图片走 pypdf）；**Capacitor iOS 正式工程/真机未做** |
| Phase 6 文件系统适配 | **部分**：`is_ios()` + `ZHISHI_IOS_DATA` + `web/` 路径已接入并通过 iOS 实测；模型/缓存目录（fastembed/ASR）仍未验证或未接入 |
| Phase 7 生命周期与性能 | **部分**：stdlib bootstrap 先显示真实 SPA（run `51712700464`：首屏 5.84s，backend 后台 37s ready）；预热/background/foreground/内存警告/WebContent 恢复已实测；真机（XR 待测）/Instruments/稳定 A/B/内存优化/按需拆分 backend 未做 |
| Phase 8 自动化构建 | macOS CI 覆盖 Phase 2/3/5/7（模拟器运行 + ARM64 编译检查 + 上传/生命周期回归）；**签名/IPA/App Store 未做** |

## 文档

- [依赖兼容性报告](./DEPENDENCY_COMPATIBILITY.md)
- [Phase 2 验收记录](./PHASE2_ACCEPTANCE.md)（CI 环境、实测结果、真实错误与修复、未验证项）
- [Phase 3 验收记录](./PHASE3_ACCEPTANCE.md)（FastAPI / Pydantic v2 / 上传 / SSE / HTTPS / SQLite）
- [Phase 5 导入探测记录](./PHASE5_IMPORT_PROBE.md)（真实 `src.main`、71 routes、iOS 路径与依赖切片）
- [Phase 5 真实 backend/前端验收](./PHASE5_SERVER_ACCEPTANCE.md)（真实 `src.main:app`、73 routes、真实前端、auth/Cookie/CSRF）
- [Phase 5 真实业务接口验收](./PHASE5_BUSINESS_ACCEPTANCE.md)（English 复习/FSRS、KB FTS5、PDF 文本降级与降级说明）
- [Phase 7 启动性能与生命周期（第一轮）](./PHASE7_PERFORMANCE_LIFECYCLE.md)（计时、pyc 预编译、生命周期 handler）
- [iPhone XR 真机部署](./XR_DEVICE.md)（需 Mac/Xcode/签名；真机结果尚未验证）
- [最终验收状态](./FINAL_STATUS.md)（已交付/已验证/未完成/已知抖动总览）
- [回归验证记录](./REGRESSION.md)（后端全量 1318 passed / 1 skipped；iOS 专项 9 passed；Android/desktop 分支保持说明）
- [iOS Wheel 构建实验](../../ios/wheels/README.md)
- [Phase 2/3 PoC 说明](../../ios/runtime-poc/README.md)
- [Phase 2 构建工作流](../../.github/workflows/ios-runtime-poc.yml)

## 已确认的架构结论

1. 运行时使用 BeeWare `Python-Apple-support` 3.13-b20（CPython 3.13.18），
   与 Android Chaquopy 的 Python 3.13 主版本一致。
2. 现有 backend 的 FastAPI 0.165 / Pydantic ≥2.12 与 Android 当前锁的
   FastAPI 0.109 / Pydantic 1.10 不一致；iOS 不能直接沿用 Android 的锁版本。
3. `pydantic-core`（Rust）、`cryptography`、`lxml`、`PyMuPDF`、`onnxruntime`、
   `sherpa-onnx` 等没有现成 iOS Python Wheel。可行路线是 iOS 原生桥
   （参考 Android 的 Kotlin ONNX/PDFBox），或在 CI 里交叉编译。
4. Phase 2 不引入任何第三方 Python 包，先验证 CPython 嵌入、回环 HTTP、
   WKWebView 同源加载和 8 个标准库模块。

## 必须保持的约束

- 不通过 subprocess 启动 Python；解释器在同一进程且只初始化一次。
- 后端只监听 `127.0.0.1`，不得监听 `0.0.0.0`。
- 数据库、用户资料和运行时生成数据放 Application Support，不写 App Bundle。
- 不为了编译通过删除现有功能；无法移植的能力要显式记录，不得静默降级。
- 模拟器通过 ≠ 真机通过 ≠ App Store 审核通过。
