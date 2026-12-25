# 在 iPhone XR 真机上运行（需要 Mac + Xcode + 你的签名）

> 重要：之前的 CI 只在 **iOS 模拟器**运行过，真机只做 `CODE_SIGNING_ALLOWED=NO` 的 ARM64 编译检查。
> 本页是给你的 iPhone XR 准备的部署步骤；**真机运行结果尚未由本仓库/CI 验证**。
> 当前会话的 Windows 环境无法连接或签名 iPhone；以下命令必须在一台装有 Xcode 16.4 的 Mac 上执行。

## 你需要准备

- Mac + Xcode 16.4（包含命令行工具），并已打开过一次 Xcode、登录你的 Apple ID；
- iPhone XR（iOS 15+，建议升级到当前可用的 iOS 18.x），数据线或同一 Wi‑Fi；
- Xcode > Settings > Accounts 里可用的 Team（免费 Apple ID 也可以，签名 7 天过期需重签）；
- 设备 UDID：`xcrun devicectl list devices`，或 Xcode > Window > Devices and Simulators；
- 一个**唯一**的 Bundle ID（例如 `com.yourname.zhishi.xr`）。不要和别人的 App 共用。

iPhone 上：

1. 设置 > 隐私与安全性 > 开发者模式（iOS 16+）打开并重启；
2. 首次连接时在手机上点“信任此电脑”；
3. 若提示“不受信任的开发者”，去 设置 > 通用 > VPN 与设备管理 信任你的开发证书。

## 方式 A：直接跑脚本（推荐）

脚本会构建前端、准备依赖、签名并安装/启动 App：

```bash
cd /path/to/zhishi
export DEVELOPMENT_TEAM="你的10位TeamID"       # Xcode 里 Team 的 ID
export DEVICE_UDID="你的iPhone-XR-UDID"
export BUNDLE_ID="com.yourname.zhishi.xr"        # 改成唯一的 bundle id
bash ios/runtime-poc/scripts/build_device.sh
```

要求：Node 22（`npm ci`）、Python 3.13、`xcodegen`（`brew install xcodegen`）、
能访问 PyPI / pypi.flet.dev（脚本会下载固定版本依赖）。
首次安装后若系统要求信任，按上面步骤在手机上确认。

注意：

- 免费 Apple ID 签名的安装约 7 天后失效，需要重新运行/重新签名；
- 脚本用 `xcrun devicectl`（Xcode 15+）；若你的 Xcode 没有该命令，用方式 B 在 Xcode 里 Run；
- 脚本使用自动签名（`-allowProvisioningUpdates`）；如果自动签名失败，先在 Xcode 里
  target → Signing & Capabilities 选好 Team，再用 Xcode Run 一次，之后可重试脚本。

## 方式 B：Xcode 图形界面

1. 在 Mac 仓库根目录执行：

   ```bash
   bash ios/runtime-poc/scripts/prepare.sh
   python3 ios/runtime-poc/scripts/prepare_backend_deps.py
   (cd frontend && npm ci && npm run build)
   rm -rf ios/runtime-poc/fastapi_app/web && cp -R frontend/dist ios/runtime-poc/fastapi_app/web
   cd ios/runtime-poc
   xcodegen generate
   open PythonRuntimePoC.xcodeproj
   ```

2. 选择 **BackendServerPoC** scheme；target → Signing & Capabilities：
   - 勾选 Automatically manage signing；
   - 选择你的 Team；
   - 把 Bundle Identifier 改成唯一的 `com.yourname.zhishi.xr`（不要用默认值）。
3. 顶部设备选择你的 **iPhone XR**，点 Run（▶）。
4. 首次部署需要手机解锁、信任；之后 App 会出现在桌面。

## 启动后的预期（未在真机验证，按模拟器结果推导）

- App 启动先显示**真实前端 SPA 画面**（模拟器最新一轮：`WEBVIEW_LOADED` 约 **5.8 秒**），
  后端仍在后台 import（模拟器约 **37 秒**才 `/health` ready）；
- 依赖后端的接口由 App 内 stdlib bootstrap 代理等待；首屏画面先出现，数据可能晚一些加载；
- 真机 A12/3GB 内存，启动/内存可能比模拟器更慢或更容易被系统回收；请以实际日志为准；
- 在 Xcode Console / Console.app 过滤 `ZHISHI_POC_` 可看启动/生命周期打点；
  例如 `ZHISHI_POC_BOOT_READY`、`ZHISHI_POC_WEBVIEW_LOADED`、`ZHISHI_POC_HEALTH_READY`、
  `ZHISHI_POC_LIFECYCLE`。

## 真机已知限制（不要当成正式版）

- 仅验证过模拟器：真机启动耗时、内存压力、后台挂起/回收、WebView 恢复均未实测；
- 没有 ONNX 语义检索/ASR、云端登录/同步/AI；iOS 检索为 FTS5；
- 没有 Capacitor iOS 正式工程，当前是原生 WKWebView PoC target；
- DOCX 图片/复杂排版、PDF 图片编码子集等限制同 [FINAL_STATUS.md](./FINAL_STATUS.md)；
- 无真机签名自动化：CI 只做 unsigned ARM64 编译检查，不能产出可安装 IPA。

## 遇到问题怎么回报

请提供：

- 设备型号/系统版本（iPhone XR + iOS 版本）、是否用脚本或 Xcode；
- `xcodebuild` / 安装报错原文（脱敏 Team ID/证书）；
- Console 里 `ZHISHI_POC_` 行、以及 App 容器里
  `Library/Application Support/ZhishiRuntimePoC/runtime.log`（可用 Xcode > Devices 获取）；
- 首屏出现时间、backend `/health` ready 时间、是否出现白屏/卡死。
