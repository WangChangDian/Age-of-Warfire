use serde::Serialize;
use std::collections::VecDeque;
use std::env;
use std::fs::File;
use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{mpsc, Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

#[cfg(unix)]
use std::os::unix::process::CommandExt;

const LOG_TAIL: usize = 90;

#[derive(Clone, Debug, Serialize)]
pub struct ConnectionInfo {
    pub base_url: String,
    pub token: String,
    pub workspace: String,
    pub backend_pid: u32,
    pub source: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct ShutdownResult {
    pub ok: bool,
    pub mode: String,
    pub message: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct SidecarStatus {
    pub phase: String,
    pub connected: bool,
    pub backend_pid: Option<u32>,
    pub error: Option<String>,
}

#[derive(Default)]
struct RuntimeState {
    connection: Option<ConnectionInfo>,
    child: Option<Child>,
    error: Option<String>,
    logs: VecDeque<String>,
}

#[derive(Clone)]
pub struct StudioState {
    inner: Arc<Mutex<RuntimeState>>,
}

impl StudioState {
    pub fn new() -> Self {
        Self { inner: Arc::new(Mutex::new(RuntimeState::default())) }
    }

    fn set_error(&self, message: String) {
        let mut guard = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        guard.error = Some(message);
    }

    fn snapshot(&self) -> (Option<ConnectionInfo>, Option<String>) {
        let guard = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        (guard.connection.clone(), guard.error.clone())
    }
}

impl Default for StudioState {
    fn default() -> Self {
        Self::new()
    }
}

pub fn repo_root_from_manifest_dir(manifest_dir: &Path) -> Option<PathBuf> {
    let root = manifest_dir.parent()?.parent()?.parent()?.to_path_buf();
    if root.join("WarfireAssetStudio").is_dir() && root.join("apps").join("warfire_asset_studio").is_dir() {
        Some(root)
    } else {
        None
    }
}

fn configured_repo_root() -> Option<PathBuf> {
    if let Some(raw) = env::var_os("WARFIRE_ASSET_STUDIO_REPO_ROOT") {
        if !raw.is_empty() {
            let path = PathBuf::from(raw);
            if path.is_dir() {
                return Some(path);
            }
        }
    }
    repo_root_from_manifest_dir(Path::new(env!("CARGO_MANIFEST_DIR")))
        .or_else(|| env::current_dir().ok().and_then(|p| {
            if p.join("WarfireAssetStudio").is_dir() { Some(p) } else if p.parent().map(|x| x.join("WarfireAssetStudio").is_dir()).unwrap_or(false) { p.parent().map(Path::to_path_buf) } else { None }
        }))
}

fn generate_token_hex() -> String {
    let mut bytes = [0u8; 32];
    let filled = File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut bytes)).is_ok();
    if !filled {
        let seed = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0) ^ ((std::process::id() as u128) << 17);
        for (i, b) in bytes.iter_mut().enumerate() {
            *b = ((seed >> ((i % 16) * 8)) & 0xff) as u8;
        }
    }
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn push_log(buffer: &Arc<Mutex<VecDeque<String>>>, line: &str) {
    if let Ok(mut guard) = buffer.lock() {
        if guard.len() >= LOG_TAIL {
            guard.pop_front();
        }
        guard.push_back(line.chars().take(600).collect());
    }
}

fn terminate_child(child: &mut Child) {
    let pid = child.id();
    #[cfg(unix)]
    {
        let _ = Command::new("/bin/kill").arg("-TERM").arg(format!("-{pid}")).status();
    }
    let deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < deadline {
        if let Ok(Some(_)) = child.try_wait() {
            return;
        }
        thread::sleep(Duration::from_millis(60));
    }
    #[cfg(unix)]
    {
        let _ = Command::new("/bin/kill").arg("-KILL").arg(format!("-{pid}")).status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

pub fn initialize_services(state: StudioState) {
    let result = (|| -> Result<ConnectionInfo, String> {
        let root = configured_repo_root().ok_or_else(|| "无法定位 Warfire 仓库根目录；请设置 WARFIRE_ASSET_STUDIO_REPO_ROOT".to_string())?;
        let app_dir = root.join("apps").join("warfire_asset_studio");
        let backend_dir = app_dir.join("backend");
        let python = env::var_os("WARFIRE_ASSET_STUDIO_PYTHON")
            .map(PathBuf::from)
            .unwrap_or_else(|| backend_dir.join(".venv").join("bin").join("python"));
        if !python.is_file() {
            return Err(format!("缺少 Asset Studio 后端 Python 环境: {}", python.display()));
        }
        let workspace = env::var_os("WARFIRE_ASSET_STUDIO_WORKSPACE")
            .map(PathBuf::from)
            .unwrap_or_else(|| root.join("build").join("warfire_asset_studio_workspace"));
        let token = generate_token_hex();
        let mut command = Command::new(&python);
        command
            .arg("-m").arg("warfire_asset_studio")
            .arg("--host").arg("127.0.0.1")
            .arg("--port").arg("0")
            .arg("--token").arg(&token)
            .arg("--workspace").arg(&workspace)
            .current_dir(&root)
            .env("PYTHONPATH", &backend_dir)
            .env("WARFIRE_ASSET_STUDIO_REPO_ROOT", &root)
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(unix)]
        {
            command.process_group(0);
        }
        let mut child = command.spawn().map_err(|e| format!("启动本地后端失败: {e}"))?;
        let backend_pid = child.id();
        let stdout = child.stdout.take().ok_or_else(|| "无法读取后端 stdout".to_string())?;
        let stderr = child.stderr.take().ok_or_else(|| "无法读取后端 stderr".to_string())?;
        let log_buffer = Arc::new(Mutex::new(VecDeque::<String>::new()));
        let (tx, rx) = mpsc::channel::<String>();

        let stdout_logs = Arc::clone(&log_buffer);
        thread::Builder::new().name("was-backend-stdout".to_string()).spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                push_log(&stdout_logs, &line);
                let _ = tx.send(line);
            }
        }).map_err(|e| format!("启动 stdout 监听失败: {e}"))?;

        let stderr_logs = Arc::clone(&log_buffer);
        thread::Builder::new().name("was-backend-stderr".to_string()).spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                push_log(&stderr_logs, &line);
            }
        }).map_err(|e| format!("启动 stderr 监听失败: {e}"))?;

        let deadline = Instant::now() + Duration::from_secs(20);
        let mut ready: Option<(String, String, String)> = None;
        while Instant::now() < deadline {
            if let Ok(Some(status)) = child.try_wait() {
                let tail = log_buffer.lock().map(|g| g.iter().cloned().collect::<Vec<_>>().join(" | ")).unwrap_or_default();
                let _ = terminate_child(&mut child);
                return Err(format!("本地后端提前退出（{status}）：{tail}"));
            }
            match rx.recv_timeout(Duration::from_millis(180)) {
                Ok(line) if line.starts_with("WAS_READY ") => {
                    let payload = line.trim_start_matches("WAS_READY ").trim();
                    match serde_json::from_str::<serde_json::Value>(payload) {
                        Ok(value) => {
                            let url = value.get("url").and_then(|v| v.as_str()).unwrap_or("").to_string();
                            if !url.is_empty() {
                                let ready_token = value.get("token").and_then(|v| v.as_str()).unwrap_or(&token).to_string();
                                let ws = value.get("workspace").and_then(|v| v.as_str()).unwrap_or("").to_string();
                                ready = Some((url, ready_token, ws));
                            }
                        }
                        Err(_) => {}
                    }
                    break;
                }
                Ok(_) => {}
                Err(mpsc::RecvTimeoutError::Timeout) => {}
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
            }
        }
        let Some((url, ready_token, ws)) = ready else {
            let tail = log_buffer.lock().map(|g| g.iter().cloned().collect::<Vec<_>>().join(" | ")).unwrap_or_default();
            let _ = terminate_child(&mut child);
            return Err(format!("等待本地后端就绪超时：{tail}"));
        };
        let connection = ConnectionInfo {
            base_url: url,
            token: ready_token,
            workspace: ws,
            backend_pid,
            source: "tauri-sidecar".to_string(),
        };
        {
            let mut guard = state.inner.lock().unwrap_or_else(|p| p.into_inner());
            guard.connection = Some(connection.clone());
            guard.child = Some(child);
            guard.error = None;
            guard.logs = log_buffer.lock().map(|g| g.clone()).unwrap_or_default();
        }
        Ok(connection)
    })();
    if let Err(error) = result {
        state.set_error(error);
    }
}

pub fn studio_connection_command(state: &StudioState) -> Result<ConnectionInfo, String> {
    let deadline = Instant::now() + Duration::from_secs(25);
    loop {
        let (connection, error) = state.snapshot();
        if let Some(connection) = connection {
            return Ok(connection);
        }
        if let Some(error) = error {
            return Err(error);
        }
        if Instant::now() >= deadline {
            return Err("本地后端尚未就绪，请查看状态或重新启动 App".to_string());
        }
        thread::sleep(Duration::from_millis(120));
    }
}

pub fn studio_status_command(state: &StudioState) -> SidecarStatus {
    let guard = state.inner.lock().unwrap_or_else(|p| p.into_inner());
    let connected = guard.connection.is_some();
    let backend_pid = guard.connection.as_ref().map(|c| c.backend_pid);
    let phase = if connected { "running" } else if guard.error.is_some() { "failed" } else { "starting" };
    SidecarStatus { phase: phase.to_string(), connected, backend_pid, error: guard.error.clone() }
}

pub fn shutdown_close(state: &StudioState) -> ShutdownResult {
    let child = {
        let mut guard = state.inner.lock().unwrap_or_else(|p| p.into_inner());
        guard.connection = None;
        guard.child.take()
    };
    if let Some(mut child) = child {
        terminate_child(&mut child);
    }
    ShutdownResult { ok: true, mode: "close".to_string(), message: "本地后端进程组已停止".to_string() }
}

pub fn shutdown_for_exit(state: &StudioState) {
    let _ = shutdown_close(state);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repo_root_resolves_from_manifest_dir() {
        let root = repo_root_from_manifest_dir(Path::new(env!("CARGO_MANIFEST_DIR"))).expect("repo root");
        assert!(root.join("WarfireAssetStudio").is_dir());
        assert!(root.join("apps/warfire_asset_studio").is_dir());
    }

    #[test]
    fn token_is_64_hex_chars() {
        let token = generate_token_hex();
        assert_eq!(token.len(), 64);
        assert!(token.chars().all(|c| c.is_ascii_hexdigit()));
    }
}
