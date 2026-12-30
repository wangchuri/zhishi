# fastapi_app_packages

由 `scripts/prepare_fastapi_deps.sh` 在 CI/本机生成，不入库：

- `ios-simulator/`：x86_64 iOS 模拟器依赖（当前 CI 为 Intel runner）；
- `ios-device/`：ARM64 真机依赖。

两套目录都包含固定版本的 `pydantic-core` iOS wheel；构建时按
`PLATFORM_NAME` 选择对应 slice，再由 Python-Apple-support 的
`install_site_packages` 移入 App 的 `python/lib/python3.13/site-packages` 并
完成原生扩展的 framework 化处理。
