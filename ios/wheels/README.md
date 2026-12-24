# iOS 原生 Wheel 构建（Phase 3C 实验）

## 目标

验证 `pydantic-core` 能否在 GitHub Actions macOS runner 上用 cibuildwheel 4.4.0
交叉编译为 iOS wheel；这是 Phase 3 FastAPI 的首要阻塞项。

## 自建实验

工作流：`.github/workflows/ios-wheels.yml`

- 固定 `pydantic-core==2.50.5` sdist + SHA256。
- `cibuildwheel==4.4.0`，`--platform ios`。
- 当前构建目标：`cp313-ios_arm64_iphoneos`（真机）+
  `cp313-ios_x86_64_iphonesimulator`（Intel 模拟器）。
- 依赖 Rust（`rustup`、`cargo`、`rustc`），通过 `xbuild-tools` 暴露给
  cibuildwheel 的隔离交叉构建环境。
- 仅构建 wheel，不执行 cibuildwheel 测试；随后在 FastAPI PoC 中验证导入和运行。

## 备选（已核对存在）

PySwift / BeeWare mobile wheel index 提供 `pydantic_core 2.46.4` 的 iOS
cp313 wheel（arm64 device / arm64 simulator / x86_64 simulator），可匹配
`pydantic==2.13.4`。若自建 2.50.5 失败，Phase 3 FastAPI PoC 可先使用该
wheel（需固定 SHA256）验证 FastAPI 栈，同时保留自建路线作为长期方案。

## 约束

- 不得把 macOS / Linux / Android 的二进制扩展改后缀放入 iOS。
- 自建 wheel 必须记录 cibuildwheel / Rust / Xcode / SDK 版本。
- 使用第三方 wheel 时必须记录来源、版本、SHA256 与审核结论。
