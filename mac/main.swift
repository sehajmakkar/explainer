// Explainer.app: a window around the local web page. It starts app.py when opened and stops it when quit.
import Cocoa
import WebKit

let address = URL(string: "http://localhost:8765/")!
// The app sits inside the project folder, so the folder can be moved as a whole.
let project = Bundle.main.bundleURL.deletingLastPathComponent()

final class App: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKDownloadDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var server: Process?

    func applicationDidFinishLaunching(_ n: Notification) {
        buildMenu()
        let config = WKWebViewConfiguration()
        config.preferences.isElementFullscreenEnabled = true
        web = WKWebView(frame: .zero, configuration: config)
        web.uiDelegate = self
        web.navigationDelegate = self
        web.underPageBackgroundColor = .black
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Explainer"
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = .black
        window.minSize = NSSize(width: 420, height: 500)
        window.isReleasedWhenClosed = false
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        state { running in
            if running == nil { self.startServer() }
            self.connect(tries: 60)
        }
    }

    /// The server's answer, or nil if it isn't running.
    func state(_ done: @escaping ([String: Any]?) -> Void) {
        var r = URLRequest(url: address.appendingPathComponent("api/state"))
        r.timeoutInterval = 2
        URLSession.shared.dataTask(with: r) { data, _, _ in
            let d = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { done(d) }
        }.resume()
    }

    func startServer() {
        let python = project.appendingPathComponent(".venv/bin/python")
        guard FileManager.default.isExecutableFile(atPath: python.path) else {
            return stopWith("Explainer can't find its files", "Keep Explainer.app inside the explainer folder. If you moved it out, put it back and open it again.")
        }
        let p = Process()
        p.executableURL = python
        p.arguments = ["-W", "ignore", project.appendingPathComponent("app.py").path, "--no-open"]
        p.currentDirectoryURL = project
        var env = ProcessInfo.processInfo.environment   // apps opened from the Dock don't see Homebrew otherwise
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + (env["PATH"] ?? "/usr/bin:/bin")
        p.environment = env
        do { try p.run(); server = p } catch { stopWith("Explainer couldn't start", error.localizedDescription) }
    }

    func connect(tries: Int) {
        state { s in
            if s != nil { self.web.load(URLRequest(url: address)) }
            else if tries > 0 { DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { self.connect(tries: tries - 1) } }
            else { self.stopWith("Explainer couldn't start", "Its local server didn't answer. Quit and open it again.") }
        }
    }

    func stopWith(_ title: String, _ text: String) {
        let a = NSAlert()
        a.messageText = title
        a.informativeText = text
        a.runModal()
        NSApp.terminate(nil)
    }

    // Closing the window keeps a video going. Clicking the Dock icon brings the window back.
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if !hasVisibleWindows { window.makeKeyAndOrderFront(nil) }
        return true
    }

    func applicationShouldTerminate(_ s: NSApplication) -> NSApplication.TerminateReply {
        guard let p = server, p.isRunning else { return .terminateNow }
        state { d in
            let busy = d?["busy"] as? Bool == true
            if busy {
                let a = NSAlert()
                a.messageText = "Videos are still being made"
                a.informativeText = "If you quit now, they stop. The next time you open Explainer, it starts them again."
                a.addButton(withTitle: "Keep Going")
                a.addButton(withTitle: "Quit Anyway")
                if a.runModal() == .alertFirstButtonReturn { return s.reply(toApplicationShouldTerminate: false) }
            }
            p.terminate()
            p.waitUntilExit()
            s.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }

    // Links to other sites open in the normal browser.
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let u = a.request.url, ["http", "https"].contains(u.scheme ?? "") { NSWorkspace.shared.open(u) }
        return nil
    }
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if a.shouldPerformDownload { return decisionHandler(.download) }
        decisionHandler(a.request.url?.host == "localhost" || a.request.url?.scheme == "about" ? .allow : .cancel)
    }

    // The "Use a PDF" button.
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let o = NSOpenPanel()
        o.beginSheetModal(for: window) { completionHandler($0 == .OK ? o.urls : nil) }
    }

    // Downloads ask where to save.
    func webView(_ w: WKWebView, navigationAction: WKNavigationAction, didBecome d: WKDownload) { d.delegate = self }
    func download(_ d: WKDownload, decideDestinationUsing r: URLResponse, suggestedFilename name: String, completionHandler: @escaping (URL?) -> Void) {
        let s = NSSavePanel()
        s.nameFieldStringValue = name
        s.beginSheetModal(for: window) { answer in
            guard answer == .OK, let u = s.url else { return completionHandler(nil) }
            try? FileManager.default.removeItem(at: u)   // the save panel already asked about replacing
            completionHandler(u)
        }
    }

    func buildMenu() {
        func menu(_ title: String, _ items: [(String, Selector, String)]) -> NSMenuItem {
            let m = NSMenu(title: title)
            items.forEach { m.addItem(withTitle: $0.0, action: $0.1, keyEquivalent: $0.2) }
            let i = NSMenuItem()
            i.submenu = m
            return i
        }
        let bar = NSMenu()
        bar.addItem(menu("Explainer", [("Hide Explainer", #selector(NSApplication.hide(_:)), "h"), ("Quit Explainer", #selector(NSApplication.terminate(_:)), "q")]))
        bar.addItem(menu("Edit", [("Undo", Selector(("undo:")), "z"), ("Redo", Selector(("redo:")), "Z"), ("Cut", #selector(NSText.cut(_:)), "x"),
                                  ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")]))
        bar.addItem(menu("Window", [("Close", #selector(NSWindow.performClose(_:)), "w"), ("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m")]))
        NSApp.mainMenu = bar
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
