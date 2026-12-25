mod sidecar;

use sidecar::{
    initialize_services, shutdown_close, shutdown_for_exit, studio_connection_command,
    studio_status_command, ShutdownResult, SidecarStatus, StudioState,
};
use tauri::{Emitter, Manager, RunEvent, WindowEvent};

#[tauri::command]
async fn studio_connection(state: tauri::State<'_, StudioState>) -> Result<sidecar::ConnectionInfo, String> {
    let state = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || studio_connection_command(&state))
        .await
        .map_err(|e| format!("等待本地服务连接失败：{e}"))?
}

#[tauri::command]
fn studio_sidecar_status(state: tauri::State<'_, StudioState>) -> SidecarStatus {
    studio_status_command(state.inner())
}

#[tauri::command]
fn studio_shutdown(app: tauri::AppHandle, window: tauri::Window, state: tauri::State<'_, StudioState>, mode: String) -> Result<ShutdownResult, String> {
    match mode.as_str() {
        "background" => {
            window.hide().map_err(|e| format!("隐藏主窗口失败：{e}"))?;
            Ok(ShutdownResult { ok: true, mode: "background".to_string(), message: "主窗口已隐藏；本地服务继续运行".to_string() })
        }
        "close" => {
            let result = shutdown_close(state.inner());
            let handle = app.clone();
            std::thread::spawn(move || {
                std::thread::sleep(std::time::Duration::from_millis(120));
                handle.exit(0);
            });
            Ok(result)
        }
        other => Err(format!("不支持的关闭模式：{other}")),
    }
}

#[tauri::command]
fn studio_show_window(window: tauri::Window) -> Result<(), String> {
    window.show().map_err(|e| format!("显示窗口失败：{e}"))?;
    window.set_focus().map_err(|e| format!("聚焦窗口失败：{e}"))?;
    Ok(())
}

pub fn run() {
    let state = StudioState::new();
    let setup_state = state.clone();
    let exit_state = state.clone();

    tauri::Builder::default()
        .manage(state)
        .invoke_handler(tauri::generate_handler![
            studio_connection,
            studio_sidecar_status,
            studio_shutdown,
            studio_show_window,
        ])
        .setup(move |app| {
            let state = setup_state.clone();
            std::thread::Builder::new()
                .name("was-sidecar-bootstrap".to_string())
                .spawn(move || initialize_services(state))
                .map_err(|e| Box::new(e) as Box<dyn std::error::Error>)?;
            let _ = app.get_webview_window("main");
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.emit("studio-close-requested", ());
            }
        })
        .build(tauri::generate_context!())
        .expect("构建 Warfire Asset Studio 失败")
        .run(move |app_handle, event| match event {
            RunEvent::Exit => shutdown_for_exit(&exit_state),
            RunEvent::Reopen { .. } => {
                if let Some(window) = app_handle.get_webview_window("main") {
                    let _ = window.show();
                    let _ = window.set_focus();
                }
            }
            _ => {}
        });
}
