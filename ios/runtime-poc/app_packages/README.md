# app_packages

Phase 2 PoC 不使用第三方 Python 包，因此这里保持为空。

Phase 3/4 会在 CI 中把 iOS 可用的 Python 依赖安装到这里，再由
`Python.xcframework/build/utils.sh` 的 `install_site_packages` 移到
`python/lib/python3.13/site-packages`，最后由 Xcode 签名。
