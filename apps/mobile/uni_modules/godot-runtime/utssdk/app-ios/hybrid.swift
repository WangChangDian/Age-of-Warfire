import Foundation
import UIKit
import WarfireIOSGodotEmbedding

/// UTS 只接触字符串和基础状态；GDTViewController、启动服务和事件队列留在原生桥内。
public final class WarfireIOSRuntimeHost: NSObject {
    private static let bridge = WarfireIOSGodotBridge.shared()

    public static func startEngine() -> Bool {
        bridge.startEngine()
    }

    public static func scheduleStartEngine() {
        // Let the host UIApplication finish creating its window before the
        // embedded engine initializes; launchGodot still starts synchronously
        // if the user enters the game first.
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
            _ = startEngine()
        }
    }

    /// Debug/device QA only: when launched with WARFIRE_IOS_QA_LAUNCH_CONFIG,
    /// the lobby forwards this config to the normal launchGodot path.
    public static func qaAutoEnterConfigJson() -> String {
        let config = ProcessInfo.processInfo.environment["WARFIRE_IOS_QA_LAUNCH_CONFIG"] ?? ""
        if config.isEmpty {
            return ""
        }
        guard bridge.isDevelopmentQaEnabled() else {
            print("WARFIRE_IOS_QA_AUTO_ENTER REJECTED development-signing-required")
            return ""
        }
        return config
    }

    public static func prepareLaunch(_ configJson: String, _ mode: String, _ ticket: String) {
        bridge.prepareLaunch(configJson, mode: mode, ticket: ticket)
    }

    public static func presentGame() -> Bool {
        bridge.presentGame()
    }

    public static func dismissGame(_ reason: String) {
        bridge.requestStopMatch(reason)
    }

    public static func pauseGame() {
        bridge.pauseGame()
    }

    public static func resumeGame() {
        bridge.resumeGame()
    }

    public static func isCloseRetryPending() -> Bool {
        bridge.isCloseRetryPending()
    }

    public static func pollEventJson() -> String {
        bridge.pollEventJson()
    }

    public static func runtimeInfoJson() -> String {
        bridge.runtimeInfoJson()
    }

    /// 只由大厅“退出 App”按钮调用；比赛内关闭视图不得调用此方法。
    public static func exitApp() {
        bridge.exitApp()
    }
}
