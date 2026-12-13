import UIKit

final class DeferredGodotAppDelegateService: GDTAppDelegateService {
    private var hostWindow: UIWindow?

    override var window: UIWindow? {
        get { hostWindow }
        set { hostWindow = newValue }
    }

    private var engineStarted = false

    override func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        // Defer engine startup until GDTViewController is attached to a visible window.
        NSLog("WarfireEmbedSmoke service deferred engine startup")
        return true
    }

    func startEngine(
        application: UIApplication,
        launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        guard !engineStarted else { return true }
        engineStarted = true
        NSLog("WarfireEmbedSmoke starting Godot engine")
        let result = super.application(application, didFinishLaunchingWithOptions: launchOptions)
        NSLog("WarfireEmbedSmoke Godot engine start result=%@", result.description)
        return result
    }
}
