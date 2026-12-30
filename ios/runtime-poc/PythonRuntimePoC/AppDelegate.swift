import UIKit
import WebKit

final class AppDelegate: UIResponder, UIApplicationDelegate, WKNavigationDelegate {
    var window: UIWindow?

    private let port = 17777                 // real FastAPI/Uvicorn backend
    private let frontendPort = 17778         // stdlib bootstrap: static SPA + API proxy
    private var useBackendDirect = false
    private var webView: WKWebView?
    private var statusLabel: UILabel?
    private var didLoadLocalPage = false
    private var isPrewarming = false
    private var realPageRequested = false
    private var appStartedAt = Date()
    private var healthStartedAt = Date()

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        let window = UIWindow(frame: UIScreen.main.bounds)
        let controller = UIViewController()
        controller.view.backgroundColor = .systemBackground

        let configuration = WKWebViewConfiguration()
        configuration.allowsInlineMediaPlayback = true
        configuration.mediaTypesRequiringUserActionForPlayback = []

        let webView = WKWebView(frame: controller.view.bounds, configuration: configuration)
        webView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        webView.navigationDelegate = self
        controller.view.addSubview(webView)

        let label = UILabel(frame: controller.view.bounds.insetBy(dx: 24, dy: 0))
        label.numberOfLines = 0
        label.textAlignment = .center
        label.font = .preferredFont(forTextStyle: .body)
        label.textColor = .secondaryLabel
        label.text = "正在启动本地 Python 运行时…"
        label.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        controller.view.addSubview(label)

        window.rootViewController = controller
        window.makeKeyAndVisible()
        self.window = window
        self.webView = webView
        self.statusLabel = label

        appStartedAt = Date()
        NSLog("ZHISHI_POC_START resource=%@", Bundle.main.resourcePath ?? "")
        registerLifecycleObservers()
        startWebViewPrewarm()
        startPythonRuntime()
        return true
    }

    /// 在 Python/backend 启动期间预热 WKWebView 内容进程，避免真实 load 时再等 40s+。
    /// 预热页不使用 127.0.0.1 主机，didFinish 时不会被误判为真实页面/已加载。
    private func startWebViewPrewarm() {
        guard let webView = webView else { return }
        isPrewarming = true
        let html = "<!doctype html><html><body style=\"margin:0;background:#faf9f8\"></body></html>"
        webView.loadHTMLString(html, baseURL: nil)
        NSLog("ZHISHI_POC_WEBVIEW_PREWARM_START elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
    }

    private var contentPort: Int { useBackendDirect ? port : frontendPort }

    private func startPythonRuntime() {
        guard let resourcePath = Bundle.main.resourcePath else {
            updateStatus("缺少应用资源目录")
            return
        }
        let supportURL: URL
        do {
            supportURL = try FileManager.default.url(
                for: .applicationSupportDirectory,
                in: .userDomainMask,
                appropriateFor: nil,
                create: true
            )
        } catch {
            updateStatus("无法创建 Application Support 目录：\(error.localizedDescription)")
            return
        }
        let dataURL = supportURL.appendingPathComponent("ZhishiRuntimePoC", isDirectory: true)
        do {
            try FileManager.default.createDirectory(at: dataURL, withIntermediateDirectories: true)
        } catch {
            updateStatus("无法创建数据目录：\(error.localizedDescription)")
            return
        }

        if let appModule = Bundle.main.object(forInfoDictionaryKey: "ZHISHI_IOS_APP_MODULE") as? String,
           !appModule.isEmpty {
            setenv("ZHISHI_IOS_APP_MODULE", appModule, 1)
        }
        if let appDir = Bundle.main.object(forInfoDictionaryKey: "ZHISHI_IOS_APP_DIR") as? String,
           !appDir.isEmpty {
            setenv("ZHISHI_IOS_APP_DIR", appDir, 1)
        }
        healthStartedAt = Date()
        PythonRuntime.shared().start(
            withResourcePath: resourcePath,
            dataDir: dataURL.path,
            port: port,
            logHandler: { [weak self] line in
                // 不要 NSLog：stderr 已接 Python 管道，会形成日志回环。
                DispatchQueue.main.async {
                    self?.updateStatus("Python: \(line)")
                }
            }
        )
        // 先等极轻的 stdlib 前端 bootstrap（通常 <1s）即可显示真实 SPA；真 backend 继续在后台 import。
        waitForBoot(attempts: 200)
        waitForBackendHealth(attempts: 300)
    }

    private func updateStatus(_ text: String) {
        statusLabel?.text = text
    }

    /// 第一阶段：只等 stdlib bootstrap 的 /boot，让真实前端画面尽早出现。
    /// backend import/uvicorn 仍可继续 20–60s，/api 请求由 bootstrap 代理等待 backend。
    private func waitForBoot(attempts: Int) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            for attempt in 1...attempts {
                if self.bootIsReady() {
                    NSLog("ZHISHI_POC_BOOT_READY attempt=\(attempt) elapsed_ms=%.0f", Date().timeIntervalSince(self.healthStartedAt) * 1000.0)
                    DispatchQueue.main.async {
                        self.realPageRequested = true
                        NSLog("ZHISHI_POC_WEBVIEW_LOAD_REQUESTED elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
                        self.webView?.load(URLRequest(url: URL(string: "http://127.0.0.1:\(self.frontendPort)/")!))
                    }
                    return
                }
                Thread.sleep(forTimeInterval: 0.25)
            }
            NSLog("ZHISHI_POC_BOOT_TIMEOUT")
            // fallback: bootstrap 没起来时退回旧路径，等真 backend 再直连。
            self.useBackendDirect = true
            self.waitForHealth(attempts: 300)
        }
    }

    /// 画面失败/重载时仍以真 backend /health 作为可服务判断；只记录、不阻塞首屏。
    private func waitForBackendHealth(attempts: Int) {
        DispatchQueue.global(qos: .utility).async { [weak self] in
            guard let self else { return }
            for attempt in 1...attempts {
                if self.healthIsReady() {
                    NSLog("ZHISHI_POC_HEALTH_READY attempt=\(attempt) elapsed_ms=%.0f", Date().timeIntervalSince(self.healthStartedAt) * 1000.0)
                    return
                }
                Thread.sleep(forTimeInterval: 0.5)
            }
            NSLog("ZHISHI_POC_HEALTH_TIMEOUT")
        }
    }

    private func waitForHealth(attempts: Int) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            for attempt in 1...attempts {
                if self.healthIsReady() {
                    NSLog("ZHISHI_POC_HEALTH_READY attempt=\(attempt) elapsed_ms=%.0f", Date().timeIntervalSince(self.healthStartedAt) * 1000.0)
                    DispatchQueue.main.async {
                        self.statusLabel?.text = "本地后端已就绪，正在加载页面…"
                        self.realPageRequested = true
                        NSLog("ZHISHI_POC_WEBVIEW_LOAD_REQUESTED elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
                        self.webView?.load(URLRequest(url: URL(string: "http://127.0.0.1:\(self.contentPort)/")!))
                    }
                    return
                }
                Thread.sleep(forTimeInterval: 0.5)
            }
            DispatchQueue.main.async {
                self.updateStatus("本地后端 30 秒内未就绪；请查看 Xcode/设备日志中的 Python 输出。")
            }
            NSLog("ZHISHI_POC_HEALTH_TIMEOUT")
        }
    }

    private func endpointIsReady(_ path: String, on port: Int) -> Bool {
        guard let url = URL(string: "http://127.0.0.1:\(port)\(path)") else { return false }
        var request = URLRequest(url: url)
        request.timeoutInterval = 2
        request.cachePolicy = .reloadIgnoringLocalCacheData
        let semaphore = DispatchSemaphore(value: 0)
        var ready = false
        URLSession.shared.dataTask(with: request) { _, response, error in
            if error == nil, let http = response as? HTTPURLResponse, http.statusCode == 200 {
                ready = true
            }
            semaphore.signal()
        }.resume()
        _ = semaphore.wait(timeout: .now() + 2.5)
        return ready
    }

    private func healthIsReady() -> Bool {
        endpointIsReady("/health", on: port)
    }

    private func bootIsReady() -> Bool {
        endpointIsReady("/boot", on: frontendPort)
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        if !realPageRequested {
            NSLog("ZHISHI_POC_WEBVIEW_PREWARM_DID_START elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
            return
        }
        NSLog("ZHISHI_POC_WEBVIEW_DID_START elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        if !realPageRequested {
            NSLog("ZHISHI_POC_WEBVIEW_PREWARM_DID_COMMIT elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
            return
        }
        NSLog("ZHISHI_POC_WEBVIEW_DID_COMMIT elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if webView.url?.host != "127.0.0.1" {
            isPrewarming = false
            NSLog("ZHISHI_POC_WEBVIEW_PREWARM_DONE elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
            return
        }
        isPrewarming = false
        guard !didLoadLocalPage else { return }
        didLoadLocalPage = true
        statusLabel?.isHidden = true
        NSLog("ZHISHI_POC_WEBVIEW_LOADED elapsed_ms=%.0f", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
        // 记录真实前端的 navigation timing，定位 34s 首屏差距（资源数/传输量/DCL/load）。
        let js = """
        (function () {
          var t = performance.timing;
          var r = performance.getEntriesByType('resource') || [];
          var transfer = 0;
          for (var i = 0; i < r.length; i++) { transfer += (r[i].transferSize || 0); }
          return JSON.stringify({
            dcl_ms: t.domContentLoadedEventEnd - t.navigationStart,
            load_ms: t.loadEventEnd - t.navigationStart,
            resources: r.length,
            transfer_bytes: transfer
          });
        })()
        """
        webView.evaluateJavaScript(js) { result, error in
            if let s = result as? String {
                NSLog("ZHISHI_POC_WEBVIEW_TIMING %@", s)
            } else {
                NSLog("ZHISHI_POC_WEBVIEW_TIMING_ERROR %@", error?.localizedDescription ?? "unknown")
            }
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        updateStatus("本地页面加载失败：\(error.localizedDescription)")
        NSLog("ZHISHI_POC_WEBVIEW_FAILED %@", error.localizedDescription)
    }

    func webView(
        _ webView: WKWebView,
        didFailProvisionalNavigation navigation: WKNavigation!,
        withError error: Error
    ) {
        updateStatus("本地页面加载失败：\(error.localizedDescription)")
        NSLog("ZHISHI_POC_WEBVIEW_PROVISIONAL_FAILED %@", error.localizedDescription)
    }

    // MARK: - iOS 生命周期（Phase 7）

    private func registerLifecycleObservers() {
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(appDidEnterBackground), name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.addObserver(self, selector: #selector(appWillEnterForeground), name: UIApplication.willEnterForegroundNotification, object: nil)
        center.addObserver(self, selector: #selector(appMemoryWarning), name: UIApplication.didReceiveMemoryWarningNotification, object: nil)
    }

    @objc private func appDidEnterBackground() {
        // iOS 可能在后台挂起/回收进程；不假设 backend 能永久后台运行，也不重复初始化解释器。
        NSLog("ZHISHI_POC_LIFECYCLE background")
    }

    @objc private func appWillEnterForeground() {
        NSLog("ZHISHI_POC_LIFECYCLE foreground")
        // 只重新检查/加载页面；PythonRuntime 单例保证不会第二次初始化或再起一个服务。
        reloadLocalPageIfNeeded()
    }

    @objc private func appMemoryWarning() {
        // 由系统决定是否回收进程；先记录，避免静默忽略。
        NSLog("ZHISHI_POC_LIFECYCLE memory_warning")
    }

    /// WKWebView 内容进程可能被系统单独回收（App 进程仍在）。
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        NSLog("ZHISHI_POC_LIFECYCLE webcontent_terminated")
        didLoadLocalPage = false
        reloadLocalPageIfNeeded()
    }

    private func reloadLocalPageIfNeeded() {
        guard !didLoadLocalPage else {
            NSLog("ZHISHI_POC_LIFECYCLE reload_not_needed")
            return
        }
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            guard self.healthIsReady() else {
                NSLog("ZHISHI_POC_LIFECYCLE reload_skipped_backend_not_ready")
                return
            }
            DispatchQueue.main.async {
                self.realPageRequested = true
                self.isPrewarming = false
                NSLog("ZHISHI_POC_WEBVIEW_LOAD_REQUESTED elapsed_ms=%.0f (reload)", Date().timeIntervalSince(self.appStartedAt) * 1000.0)
                self.statusLabel?.isHidden = false
                self.webView?.load(URLRequest(url: URL(string: "http://127.0.0.1:\(self.contentPort)/")!))
            }
        }
    }
}
