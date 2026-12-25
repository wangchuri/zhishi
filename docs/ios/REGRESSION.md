# 回归验证记录（Android / desktop 兼容性）

日期：2026-12-24（2026-12-25 追加 PDF 图片 fallback 与重跑）
分支：`feat/ios-runtime-poc`；本轮代码基线 `f799678`（文档提交在其后）
主机：Windows，项目 `.venv`（Python 3.12.13，桌面/后端依赖已安装）

## 1. 后端全量测试（主机）

命令：

```bash
python -m pytest backend/tests -q --maxfail=5
```

结果：

```text
1318 passed, 1 skipped, 25 warnings in 196.20s (0:03:16)
```

- 本轮只新增/修改 iOS 条件分支与测试，没有移除 Android/desktop 分支：
  - `parser.py`：PDF 文本/扫描判定仍 `is_android() or is_ios()` 共用 pdfminer；
    PDF 图片 iOS → warning + `{}`；DOCX 仅在 `is_ios()` 时走 stdlib fallback，
    Android/desktop 仍 `python-docx`；
  - `rag.py`：`_pick_mobile_store()` 仅在 `is_mobile()` 时选用；Android 仍走原有
    ONNX→FTS5 逻辑，iOS 走 FTS5 + warning；
  - `paths.py`：`is_ios()` 仅由 `ZHISHI_IOS=1`/`sys.platform == "ios"` 触发，
    Android/desktop 的目录逻辑未改。
- 标记 1 skipped 为既有跳过用例。
- **一次性抖动记录（未定位）**：加入 PDF 图片测试后的一次全量重跑，在 `test_gateway_client`
  前 5 个用例失败（`5 failed, 27 passed`，9s 停止）；单独跑 `test_gateway_client.py` 为
  `39 passed`，再次全量重跑为 `1317 passed, 1 skipped`。该失败在本次改动前后均未稳定复现，
  不能排除网关测试自身的环境/顺序 flakiness；不应忽略，后续应在 CI 中观察。

## 2. iOS 专项单测（主机，iOS 环境变量）

```text
test_ios_paths.py + test_ios_native_fallbacks.py: 9 passed
```

覆盖：iOS 数据/前端目录、iOS FTS5 选择、iOS PDF 文本/pdfminer 与图片降级、
iOS DOCX stdlib fallback（含 markdown 表格）；iOS PDF 图片 pypdf fallback（JPEG/PNG 可解码）。

## 3. CI 证据（模拟器）

本轮前序 CI 成功用例（均含真实前端构建、TXT/PDF/DOCX 上传、English/KB、
生命周期事件与 ARM64 设备编译）：

- `#51615146761`：DOCX fallback + 上传 + 全生命周期回归；
- `#51612561196`：模拟器内存警告 + 全生命周期；
- `#51609048004`：真实 background/foreground；
- `#51592292005`：启动计时 / pyc 预编译 / WebContent 恢复。

## 3.1 2026-12-25 追加测试（共享 backend lazy 改造后）

- 主机 3 次 fresh-process `import src.main`（Windows host）：**1.915s / 1.570s / 1.522s**；
  routes=61（初始）；`src.services.kb`/`numpy`/`core.llm` 均不在启动 import；
- 后端全量：**1318 passed, 1 skipped**（196.20s，25 warnings）；
- **Android Chaquopy probe APK 构建成功**：run
  [51777334517](https://github.com/wangchuri/zhishi/actions/runs/51777334517)，artifact
  `chaquopy-probe-apk` 约 136MB；说明 lazy KB/parse/LLM 等共享 backend 改动可打入 Android APK。
  - 但该 workflow 只构建 APK，**没有安装/运行 Android App，也没有测 Android 启动耗时**；
  - 因此只能证明 Android 构建未被破坏，不能证明 Android 体验已改善。

## 4. 未完成 / 不能宣称

- ❌ 未运行 Android Gradle/APK 构建；未运行 desktop 打包构建。当前结论是
  **后端全量单测 + Android/desktop 分支保持**，不是实际 Android/desktop 构建验收。
- ❌ 未跑真实前端 UI 全流程（Playwright/XCTest 点击）；仅真实首页加载 +
  真实 HTTP 业务接口 + WKWebView JS timing。
- ❌ 未运行云端相关端到端（云登录/同步/AI）；`_current_platform()` 在 iOS 上
  仍返回 `desktop`，云端是否接受 `ios` 未核对。
- ❌ 真机运行、签名/公证/App Store、Instruments/真机内存、完整原生能力
  （ONNX/ASR/PDFKit 图片/lxml）仍未完成。
