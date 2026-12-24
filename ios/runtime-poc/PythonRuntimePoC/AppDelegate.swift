import UIKit
import WebKit

final class AppDelegate: UIResponder, UIApplicationDelegate, WKNavigationDelegate {
    var window: UIWindow?

    private let port = 17777
    private var webView: WKWebView?
    private var statusLabel: UILabel?
    private var didLoadLocalPage = false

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

        NSLog("ZHISHI_POC_START resource=%@", Bundle.main.resourcePath ?? "")
        startPythonRuntime()
        return true
    }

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
        waitForHealth(attempts: 300)
    }

    private func updateStatus(_ text: String) {
        statusLabel?.text = text
    }

    private func waitForHealth(attempts: Int) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self else { return }
            for _ in 0..<attempts {
                if self.healthIsReady() {
                    DispatchQueue.main.async {
                        self.statusLabel?.text = "本地后端已就绪，正在加载页面…"
                        self.webView?.load(URLRequest(url: URL(string: "http://127.0.0.1:\(self.port)/")!))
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

    private func healthIsReady() -> Bool {
        guard let url = URL(string: "http://127.0.0.1:\(port)/health") else { return false }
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

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard !didLoadLocalPage else { return }
        didLoadLocalPage = true
        statusLabel?.isHidden = true
        NSLog("ZHISHI_POC_WEBVIEW_LOADED")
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
}
