# Phase 5 验收记录：真实 backend + 真实前端在 iOS 运行

日期：2026-12-24
CI：[iOS Real Backend Server PoC #51579947506](https://github.com/wangchuri/zhishi/actions/runs/51579947506)（成功）
分支：`feat/ios-runtime-poc`，提交 `7678083`
前置：[Phase 5 导入探测](./PHASE5_IMPORT_PROBE.md)（run 51572982759）

## 1. 目标与结果

把真实 `src.main:app`（不是 probe app）作为 iOS 本地 HTTP 服务运行，并让
WKWebView 加载真实前端 `dist`。

| 项 | 结果 |
|---|---|
| 目标 | 新增 `BackendServerPoC` Xcode target |
| 后端入口 | `fastapi_app/ios_server.py`：准备 iOS 数据/config → `from src.main import app` → uvicorn 后台线程 |
| 前端 | CI：`npm ci` + `npm run build`；`frontend/dist` → `fastapi_app/web`（App Bundle 只读资源） |
| 监听 | `127.0.0.1:17777`；`workers=1, loop=asyncio, http=h11, reload=False, log_config=None` |
| 模拟器 | iPhone 16 Pro / iOS 18.5；Xcode 16.4；CPython 3.13.18 |
| 设备 | ARM64 generic iOS unsigned 编译成功（**未真机运行**） |

CI 最终输出 `POC_BACKEND_SERVER_OK`，设备构建 `** BUILD SUCCEEDED **`。

## 2. 模拟器实测

### 2.1 启动

```json
{"status":"ok","platform":"ios","python":"3.13.18","uptime_seconds":13.4,"routes":73}
```

（`routes=73` 包含静态托管 mount；此前 import probe 是 71，差异来自前端静态资源挂载。）

冷启动相对较慢：同一 backend 的 `import src.main` 在 import probe 中约 27.2s；
本轮健康检查在 13.4s uptime 就绪（不同 run，首次覆盖了缓存/文件布局差异），
最高观察到约 38s。**这些不是最终性能数据，必须专门测量。**

### 2.2 真实前端

- `GET /` → 200，真实 Vite 构建的 `index.html`；`GET /login` → 200（SPA fallback）；
- 从 index 提取 `/assets/*.js` 并请求 → 200，静态资源由 `src.main` 的 StaticFiles 托管；
- WKWebView 加载真实首页，App 日志出现 `ZHISHI_POC_WEBVIEW_LOADED`（从 App 容器
  `runtime.log` 读取）。

### 2.3 真实 API：认证、Cookie、CSRF

全新数据目录：

- `GET /api/v1/auth/status` → `{"configured":false,"authenticated":false,...}`；
- 无 Cookie `GET /api/v1/system/mineru` → **401**；
- `POST /api/v1/auth/setup`（`ios-ci` / 测试密码）→ 200；响应头：
  `Set-Cookie: zhishi_session=...; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax`；
- 带 Cookie `GET /api/v1/auth/status` → `configured=true, authenticated=true`；
- 带 Cookie `GET /api/v1/system/mineru` → 200，真实读取 iOS App 私有目录的 config
  （`.../Application Support/ZhishiRuntimePoC/config.yml`）；
- 带 Cookie + `Origin: http://evil.example` 的 `POST /api/v1/auth/logout` → **403**
  （跨站请求被拒绝）；
- 未关闭 CORS/CSRF/Origin 校验；同源 `127.0.0.1:17777` 下 Cookie 正常工作。

### 2.4 本轮修的真实问题

真实 backend 首次导入/启动约 38 秒，而 `AppDelegate` 原健康检查只等 30 秒，
导致 App 报“本地后端未就绪”、WKWebView 没有加载页面（上一轮 CI 失败的实际原因）。

- 修复：健康检查等待上限从 30s 调整为 **150s**（`waitForHealth(attempts: 300)`）；
- 仍保留失败状态提示，不会静默卡死；
- 后续应优化启动时间，而不是长期依赖 150s 超时（Phase 7）。

## 3. 尚未验证 / 不能宣称

- ❌ 物理 ARM64 真机运行、签名/公证、TestFlight/App Store。
- ❌ 真实前端的完整业务流程手工/自动化验收（只验证了首页/登录页/静态资源与 API 基础链路）。
- ❌ 登录后的真实业务接口全量：题库、材料上传解析、聊天/流式、English 复习、同步、插件等。
- ❌ 真实 SSE 接口、真实业务文件上传、长连接/断线恢复。
- ❌ 云端 zhixu 登录、AI/OCR/ASR、插件市场；`zhixu.base_url` 目前默认 `127.0.0.1:8765`，
  构建时如何注入生产/测试地址尚未定。
- ❌ `_current_platform()` 目前只认 `android/web/desktop`，iOS 下默认会报
  `X-Device-Platform: desktop`；云端契约是否接受 `ios` 尚未核对。
- ❌ 惰性原生依赖：lxml、PyMuPDF、onnxruntime、tokenizers、chromadb、fastembed、
  sherpa-onnx、soundfile、fsrs、pdfminer 等本地功能未真实调用验证。
- ❌ 后台/内存/性能；首次 backend 启动 13–38s 需要优化。
- ❌ Capacitor iOS 正式工程（当前仍是原生 WKWebView PoC）。

## 4. 下一步

1. 逐项跑真实业务 API + 前端主流程（先 auth/setup/login、题库、English 复习）；
2. 处理 `_current_platform()` 的 iOS 类型与云端契约；
3. 核对/降级惰性原生依赖，保证不静默删功能；
4. 优化 backend 启动（import 时间、bytecode、懒加载、减小首包）；
5. 再进入 Phase 6/7（缓存/模型目录、后台与内存、性能测量）。
