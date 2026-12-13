import UIKit

@main
final class WarfireEmbedSmokeAppDelegate: GDTAppDelegate {
    private var godotViewController: GDTViewController?
    private var godotService: DeferredGodotAppDelegateService?
    private var lobbyViewController: HostLobbyViewController?

    override func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        NSLog("WarfireEmbedSmoke didFinishLaunching begin")
        let godotService = DeferredGodotAppDelegateService()
        GDTAppDelegate.addService(godotService)
        self.godotService = godotService

        let lobbyViewController = HostLobbyViewController()
        lobbyViewController.onEnterGame = { [weak self] in
            self?.showGodot()
        }

        let window = UIWindow(frame: UIScreen.main.bounds)
        window.rootViewController = lobbyViewController
        window.makeKeyAndVisible()
        godotService.window = window
        self.lobbyViewController = lobbyViewController

        let launched = super.application(application, didFinishLaunchingWithOptions: launchOptions)
        window.layoutIfNeeded()
        let engineStarted = godotService.startEngine(application: application, launchOptions: launchOptions)
        NSLog("WarfireEmbedSmoke engineStarted=%@ launched=%@", engineStarted.description, launched.description)
        if engineStarted && ProcessInfo.processInfo.environment["WARFIRE_SMOKE_AUTO_SHOW"] == "1" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
                self?.showGodot()
            }
        }
        return launched && engineStarted
    }

    private func showGodot() {
        guard let lobbyViewController else { return }

        let godotViewController: GDTViewController
        if let existingViewController = self.godotViewController {
            godotViewController = existingViewController
        } else {
            // Godot engine globals must be initialized before GDTView is created.
            godotViewController = GDTViewController()
            GDTAppDelegateService.viewController = godotViewController
            installHostExitButton(on: godotViewController)
            self.godotViewController = godotViewController
        }

        guard godotViewController.presentingViewController == nil else { return }
        godotViewController.modalPresentationStyle = .fullScreen
        lobbyViewController.present(godotViewController, animated: true)
    }

    private func installHostExitButton(on controller: GDTViewController) {
        controller.loadViewIfNeeded()
        let exitButton = UIButton(type: .system)
        exitButton.setTitle("返回宿主", for: .normal)
        exitButton.setTitleColor(.white, for: .normal)
        exitButton.backgroundColor = UIColor.black.withAlphaComponent(0.72)
        exitButton.layer.cornerRadius = 10
        exitButton.frame = CGRect(x: 20, y: 20, width: 120, height: 44)
        exitButton.autoresizingMask = [.flexibleRightMargin, .flexibleBottomMargin]
        exitButton.addAction(UIAction { [weak self] _ in
            self?.dismissGodot()
        }, for: .touchUpInside)
        controller.view.addSubview(exitButton)
    }

    private func dismissGodot() {
        godotViewController?.dismiss(animated: true)
    }
}
