import ApplicationServices
import AppKit
import CoreGraphics
import Foundation

func axAttribute(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    let result = AXUIElementCopyAttributeValue(element, name as CFString, &value)
    return result == .success ? value : nil
}

func stringAttribute(_ element: AXUIElement, _ name: String) -> String {
    guard let value = axAttribute(element, name) else { return "" }
    if let text = value as? String { return text }
    if let number = value as? NSNumber { return number.stringValue }
    return ""
}

func boolAttribute(_ element: AXUIElement, _ name: String, default defaultValue: Bool = false) -> Bool {
    guard let value = axAttribute(element, name) else { return defaultValue }
    if let flag = value as? Bool { return flag }
    if let number = value as? NSNumber { return number.boolValue }
    return defaultValue
}

func pointAttribute(_ element: AXUIElement, _ name: String) -> CGPoint? {
    guard let raw = axAttribute(element, name) else { return nil }
    let value = raw as! AXValue
    var point = CGPoint.zero
    return AXValueGetValue(value, .cgPoint, &point) ? point : nil
}

func sizeAttribute(_ element: AXUIElement, _ name: String) -> CGSize? {
    guard let raw = axAttribute(element, name) else { return nil }
    let value = raw as! AXValue
    var size = CGSize.zero
    return AXValueGetValue(value, .cgSize, &size) ? size : nil
}

struct AXNode {
    let element: AXUIElement
    let depth: Int
    let role: String
    let title: String
    let description: String
    let value: String
    let help: String
    let identifier: String
    let enabled: Bool
    let focused: Bool
    let position: CGPoint?
    let size: CGSize?

    var searchable: String {
        [title, description, value, help, identifier].filter { !$0.isEmpty }.joined(separator: " | ")
    }

    var visible: Bool {
        guard let size else { return false }
        return size.width > 0.5 && size.height > 0.5
    }

    func dictionary() -> [String: Any] {
        var item: [String: Any] = [
            "depth": depth,
            "role": role,
            "title": title,
            "description": description,
            "value": value,
            "help": help,
            "identifier": identifier,
            "enabled": enabled,
            "focused": focused,
        ]
        if let position { item["x"] = position.x; item["y"] = position.y }
        if let size { item["w"] = size.width; item["h"] = size.height }
        return item
    }
}

func collectNodes(_ root: AXUIElement, maxNodes: Int = 1200, maxDepth: Int = 48) -> [AXNode] {
    var output: [AXNode] = []
    func walk(_ element: AXUIElement, _ depth: Int) {
        if output.count >= maxNodes || depth > maxDepth { return }
        let role = stringAttribute(element, kAXRoleAttribute as String)
        let rawValue = axAttribute(element, kAXValueAttribute as String)
        let value = rawValue.map { String(describing: $0) } ?? ""
        let node = AXNode(
            element: element,
            depth: depth,
            role: role,
            title: stringAttribute(element, kAXTitleAttribute as String),
            description: stringAttribute(element, kAXDescriptionAttribute as String),
            value: String(value.prefix(500)),
            help: stringAttribute(element, kAXHelpAttribute as String),
            identifier: stringAttribute(element, kAXIdentifierAttribute as String),
            enabled: boolAttribute(element, kAXEnabledAttribute as String, default: true),
            focused: boolAttribute(element, kAXFocusedAttribute as String),
            position: pointAttribute(element, kAXPositionAttribute as String),
            size: sizeAttribute(element, kAXSizeAttribute as String)
        )
        output.append(node)
        if let rawChildren = axAttribute(element, kAXChildrenAttribute as String) {
            let children = rawChildren as! [AXUIElement]
            for child in children { walk(child, depth + 1) }
        }
    }
    walk(root, 0)
    return output
}

func appElement(_ pid: pid_t) -> AXUIElement {
    AXUIElementCreateApplication(pid)
}

func windowElement(_ pid: pid_t) -> AXUIElement? {
    let app = appElement(pid)
    if let raw = axAttribute(app, kAXWindowsAttribute as String) {
        let windows = raw as! [AXUIElement]
        return windows.first
    }
    return nil
}

func emitJSON(_ value: Any) {
    let data = try! JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data([10]))
}

func activate(_ pid: pid_t) {
    if let app = NSRunningApplication(processIdentifier: pid) {
        app.activate(options: [.activateIgnoringOtherApps])
        usleep(120_000)
    }
}

let arguments = CommandLine.arguments
guard arguments.count >= 3, let pidValue = Int32(arguments[2]) else {
    fputs("usage: wkwebview_ax <tree|press|focus|frame|window-id|front|keycode|move|wheel> <pid> ...\n", stderr)
    exit(2)
}
let command = arguments[1]
let pid = pid_t(pidValue)

switch command {
case "tree":
    guard let window = windowElement(pid) else { emitJSON(["error": "window_not_found"]); exit(1) }
    let nodes = collectNodes(window)
    emitJSON(["pid": Int(pid), "nodes": nodes.map { $0.dictionary() }])
case "press", "focus":
    guard arguments.count >= 5 else { emitJSON(["ok": false, "error": "query_required"]); exit(2) }
    let roleFilter = arguments[3] == "*" ? "" : arguments[3]
    let query = arguments[4].lowercased()
    guard let window = windowElement(pid) else { emitJSON(["ok": false, "error": "window_not_found"]); exit(1) }
    let nodes = collectNodes(window)
    let candidates = nodes.filter {
        !$0.role.isEmpty && $0.visible && $0.enabled
            && (roleFilter.isEmpty || $0.role == roleFilter)
            && $0.searchable.lowercased().contains(query)
    }
    guard let match = candidates.first else {
        emitJSON(["ok": false, "error": "not_found", "query": query, "role": roleFilter,
                  "available": nodes.filter { ["AXButton", "AXLink", "AXCheckBox", "AXRadioButton"].contains($0.role) && $0.visible }.prefix(30).map { ["role": $0.role, "text": $0.searchable] }])
        exit(1)
    }
    let result: AXError
    if command == "press" {
        result = AXUIElementPerformAction(match.element, kAXPressAction as CFString)
    } else {
        result = AXUIElementSetAttributeValue(match.element, kAXFocusedAttribute as CFString, kCFBooleanTrue)
    }
    emitJSON(["ok": result == .success, "result": result.rawValue, "role": match.role, "text": match.searchable])
    if result != .success { exit(1) }
case "frame":
    guard arguments.count >= 7, let x = Double(arguments[3]), let y = Double(arguments[4]),
          let width = Double(arguments[5]), let height = Double(arguments[6]),
          let window = windowElement(pid) else { emitJSON(["ok": false, "error": "invalid_frame"]); exit(2) }
    var point = CGPoint(x: x, y: y)
    var size = CGSize(width: width, height: height)
    let pointValue = AXValueCreate(.cgPoint, &point)!
    let sizeValue = AXValueCreate(.cgSize, &size)!
    let p = AXUIElementSetAttributeValue(window, kAXPositionAttribute as CFString, pointValue)
    let s = AXUIElementSetAttributeValue(window, kAXSizeAttribute as CFString, sizeValue)
    usleep(250_000)
    let actualPosition = pointAttribute(window, kAXPositionAttribute as String) ?? .zero
    let actualSize = sizeAttribute(window, kAXSizeAttribute as String) ?? .zero
    emitJSON(["ok": p == .success && s == .success, "position": [actualPosition.x, actualPosition.y], "size": [actualSize.width, actualSize.height]])
case "window-id":
    let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
    let windows = list.filter { ($0[kCGWindowOwnerPID as String] as? Int32) == pid && ($0[kCGWindowLayer as String] as? Int) == 0 }
    let sorted = windows.sorted {
        let a = ($0[kCGWindowBounds as String] as? [String: Any])?["Width"] as? Double ?? 0
        let b = ($1[kCGWindowBounds as String] as? [String: Any])?["Width"] as? Double ?? 0
        return a > b
    }
    guard let first = sorted.first, let number = first[kCGWindowNumber as String] as? Int else { emitJSON(["ok": false, "error": "window_id_not_found"]); exit(1) }
    emitJSON(["ok": true, "window_id": number, "owner": first[kCGWindowOwnerName as String] ?? "", "bounds": first[kCGWindowBounds as String] ?? [:]])
case "front":
    activate(pid)
    emitJSON(["ok": true])
case "keycode":
    guard arguments.count >= 4, let code = UInt16(arguments[3]) else { emitJSON(["ok": false, "error": "keycode_required"]); exit(2) }
    let flagsArg = arguments.count >= 5 ? arguments[4] : ""
    var flags: CGEventFlags = []
    if flagsArg.contains("cmd") { flags.insert(.maskCommand) }
    if flagsArg.contains("shift") { flags.insert(.maskShift) }
    if flagsArg.contains("alt") { flags.insert(.maskAlternate) }
    if flagsArg.contains("ctrl") { flags.insert(.maskControl) }
    activate(pid)
    let source = CGEventSource(stateID: .hidSystemState)
    let down = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: true)!
    let up = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: false)!
    down.flags = flags; up.flags = flags
    down.post(tap: .cghidEventTap); usleep(30_000); up.post(tap: .cghidEventTap)
    emitJSON(["ok": true])
case "move":
    guard arguments.count >= 5, let x = Double(arguments[3]), let y = Double(arguments[4]) else { exit(2) }
    activate(pid)
    let point = CGPoint(x: x, y: y)
    CGWarpMouseCursorPosition(point)
    CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
    emitJSON(["ok": true, "x": x, "y": y])
case "click":
    guard arguments.count >= 5, let x = Double(arguments[3]), let y = Double(arguments[4]) else { exit(2) }
    activate(pid)
    let point = CGPoint(x: x, y: y)
    CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(40_000)
    CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(50_000)
    CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
    emitJSON(["ok": true, "x": x, "y": y])
case "drag":
    guard arguments.count >= 7,
          let x1 = Double(arguments[3]), let y1 = Double(arguments[4]),
          let x2 = Double(arguments[5]), let y2 = Double(arguments[6]) else { exit(2) }
    activate(pid)
    let start = CGPoint(x: x1, y: y1)
    let end = CGPoint(x: x2, y: y2)
    CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: start, mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(80_000)
    CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: start, mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(80_000)
    for step in 1...10 {
        let fraction = Double(step) / 10.0
        let point = CGPoint(x: x1 + (x2 - x1) * fraction, y: y1 + (y2 - y1) * fraction)
        CGEvent(mouseEventSource: nil, mouseType: .leftMouseDragged, mouseCursorPosition: point, mouseButton: .left)?.post(tap: .cghidEventTap)
        usleep(18_000)
    }
    CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: end, mouseButton: .left)?.post(tap: .cghidEventTap)
    emitJSON(["ok": true, "from": [x1, y1], "to": [x2, y2]])
case "wheel":
    guard arguments.count >= 6, let x = Double(arguments[3]), let y = Double(arguments[4]), let delta = Int32(arguments[5]) else { exit(2) }
    activate(pid)
    CGWarpMouseCursorPosition(CGPoint(x: x, y: y))
    CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: CGPoint(x: x, y: y), mouseButton: .left)?.post(tap: .cghidEventTap)
    usleep(50_000)
    let event = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: delta, wheel2: 0, wheel3: 0)!
    event.post(tap: .cghidEventTap)
    emitJSON(["ok": true])
default:
    fputs("unknown command\n", stderr)
    exit(2)
}
