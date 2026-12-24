# iOS 原生 Wheel 构建（Phase 3C）

## 结果（2026-12-24）

`pydantic-core 2.50.5` 已在 GitHub Actions macOS runner 上通过 cibuildwheel 4.4.0
交叉编译为 iOS wheel，成功产出 cp313 的模拟器与真机两个 wheel：

| slice | wheel | SHA256 |
|---|---|---|
| x86_64 simulator | `pydantic_core-2.50.5-cp313-cp313-ios_15_0_x86_64_iphonesimulator.whl` | `fd951a2278359c6d304098c6b47c71639b857a2fdb616a5665ec537360ccfb42` |
| arm64 device | `pydantic_core-2.50.5-cp313-cp313-ios_15_0_arm64_iphoneos.whl` | `54588149e4881a64c7310e440411c76a7a661ff9ab5659245e51535c483adf41` |

CI：[iOS Python Wheels #51542624286](https://github.com/wangchuri/zhishi/actions/runs/51542624286)
（成功；2 wheels produced in 23 minutes）

- 构建环境：`macos-15-intel`，Xcode 16.4 / iOS SDK 18.5，Rust 1.100.1，
  CPython 3.13.18（cibuildwheel iOS cross venv），`IPHONEOS_DEPLOYMENT_TARGET=15.0`。
- 构建配置：`cibuildwheel==4.4.0 --platform ios`，`CIBW_ARCHS_IOS="arm64_iphoneos x86_64_iphonesimulator"`，
  `xbuild-tools = cargo rustc rustup`，`build` frontend + maturin。
- wheel 已复制到 [`prebuilt/`](./prebuilt/) 供 Phase 3 FastAPI CI 使用；
  `ios/runtime-poc/scripts/prepare_fastapi_deps.sh` 会校验上表 SHA256。
- 重新生成：手动触发 `.github/workflows/ios-wheels.yml`，下载 artifact 后替换 `prebuilt/`。
- `ios_15_0` tag 与 App 的 iOS 15.0 deployment target 一致。

## 构建中遇到的实际问题

- `rustup target add aarch64-apple-ios-simulator` 在 Rust 1.100.1 上报
  “stable-x86_64-apple-darwin does not support target”；当前 CI 只需要
  `aarch64-apple-ios` + `x86_64-apple-ios`，移除后构建通过。
  Apple Silicon 模拟器需要另行验证（可能需要升级/切换 Rust target）。
- 单次两个 arch 的 release 构建约 23 分钟（LTO release）；不要在普通文档改动时触发。

## 其他 iOS 原生依赖（Phase 5）

`native_lock.json` 固定了 SQLAlchemy 2.0.49、greenlet 3.5.1、numpy 2.4.6、
cryptography 48.0.0、cffi 2.0.0（PySwift mobile wheels）与 MarkupSafe 3.0.4
（PyPI cp313 iOS wheel）的文件名/URL/SHA256，以及 PyYAML 6.0.5 纯 Python sdist。
`ios/runtime-poc/scripts/prepare_backend_deps.py` 会逐文件校验并安装到模拟器/真机切片。
可用性已由 Phase 5 的真实 `src.main` import 验证（模拟器）。

## 早期备选路线（保留记录）

PySwift / BeeWare mobile wheel index 提供 `pydantic_core 2.46.4` 的 iOS
cp313 wheel，对应 `pydantic==2.13.4`；在自建 wheel 完成前，Phase 3 曾用该
组合跑通 FastAPI 栈（CI #51542264084）。现在 FastAPI PoC 已切到自建
2.50.5 + pydantic 2.14.4，与桌面/backend 版本对齐；不再依赖第三方 wheel。

## 约束

- 不得把 macOS / Linux / Android 的二进制扩展改后缀放入 iOS。
- 自建 wheel 必须记录 cibuildwheel / Rust / Xcode / SDK 版本与 SHA256。
