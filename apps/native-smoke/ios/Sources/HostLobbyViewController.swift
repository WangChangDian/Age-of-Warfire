import UIKit

final class HostLobbyViewController: UIViewController {
    var onEnterGame: (() -> Void)?

    private let statusLabel = UILabel()

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 0.07, green: 0.06, blue: 0.05, alpha: 1.0)

        let title = UILabel()
        title.text = "Warfire iOS Embed Smoke"
        title.textColor = UIColor(red: 0.95, green: 0.78, blue: 0.45, alpha: 1.0)
        title.font = .boldSystemFont(ofSize: 32)
        title.textAlignment = .center

        let subtitle = UILabel()
        subtitle.text = "宿主大厅 → GDTViewController → 返回宿主"
        subtitle.textColor = .lightGray
        subtitle.font = .systemFont(ofSize: 16)
        subtitle.textAlignment = .center

        let enter = UIButton(type: .system)
        enter.setTitle("进入 Godot", for: .normal)
        enter.setTitleColor(.black, for: .normal)
        enter.backgroundColor = UIColor(red: 0.73, green: 0.54, blue: 0.29, alpha: 1.0)
        enter.titleLabel?.font = .boldSystemFont(ofSize: 20)
        enter.layer.cornerRadius = 8
        enter.addAction(UIAction { [weak self] _ in
            self?.statusLabel.text = "正在展示 Godot..."
            self?.onEnterGame?()
        }, for: .touchUpInside)

        let stack = UIStackView(arrangedSubviews: [title, subtitle, enter, statusLabel])
        stack.axis = .vertical
        stack.alignment = .center
        stack.spacing = 24
        stack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            enter.widthAnchor.constraint(equalToConstant: 240),
            enter.heightAnchor.constraint(equalToConstant: 56),
        ])
    }
}
