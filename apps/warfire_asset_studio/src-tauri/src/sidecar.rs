use serde::Serialize;
use std::collections::{BTreeMap, VecDeque};
use std::env;
use std::ffi::OsString;
use std::fs::{self, File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
#[cfg(unix)]
use std::os::unix::fs::OpenOptionsExt;
#[cfg(unix)]
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{mpsc, Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const LOG_TAIL: usize = 90;
const PYTHON_MODULE: &str = "warfire_asset_studio";
const PASS_THROUGH_ENV: &[&str] = &[
    "WAS_ALLOWED_ORIGINS",
    "WAS_DISABLE_GENERATION_RUNNER",
    "WAS_ALLOW_PAID_GENERATION",
    "WAS_ARK_ENDPOINT_ID",
    "WAS_BLENDER_PATH",
    "WAS_GODOT_PATH",
    "WAS_UNIRIG_MANIFEST",
    "WAS_KIMODO_MANIFEST",
    "WAS_UNIRIG_HOME",
    "WAS_KIMODO_HOME",
    "WAS_TRELLIS2_HOME",
    // Paid-generation credentials are forwarded only to the backend process.
    // Backend subprocesses must use an explicit allow-list and drop these keys.
    "ARK_API_KEY",
    "FAL_KEY",
];
const INHERITED_BASE_ENV: &[&str] = &["HOME", "USER", "LOGNAME", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL", "LC_CTYPE", "TZ"];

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
    registration: Option<PathBuf>,
}

impl Drop for RuntimeState {
    fn drop(&mut self) {
        if let Some(mut child) = self.child.take() {
            let _ = terminate_child(&mut child);
        }
        if let Some(path) = self.registration.take() {
            let _ = fs::remove_file(path);
        }
    }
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

fn bundled_runtime_python(root: &Path) -> Option<PathBuf> {
    let bin = root.join("runtime").join("python").join("bin");
    for name in ["python3.13", "python3", "python"] {
        let candidate = bin.join(name);
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}

fn bundled_repo_root_from_exe(exe: &Path) -> Option<PathBuf> {
    // Installed macOS bundle layout:
    //   Warfire Asset Studio.app/Contents/MacOS/warfire-asset-studio
    //   Warfire Asset Studio.app/Contents/Resources/was/{apps,WarfireAssetStudio,runtime,tools}
    let contents = exe.parent()?.parent()?;
    let was = contents.join("Resources").join("was");
    let backend = was.join("apps").join("warfire_asset_studio").join("backend");
    let resources = was.join("apps").join("warfire_asset_studio").join("resources");
    if backend.join(PYTHON_MODULE).is_dir()
        && bundled_runtime_python(&was).is_some()
        && resources.is_dir()
        && was.join("WarfireAssetStudio").is_dir()
        && was.join("tools").join("art_pipeline").is_dir()
    {
        Some(was)
    } else {
        None
    }
}

fn bundled_repo_root() -> Option<PathBuf> {
    env::current_exe().ok().and_then(|exe| bundled_repo_root_from_exe(&exe))
}

fn installed_workspace_root() -> Option<PathBuf> {
    env::var_os("HOME").map(|home| {
        PathBuf::from(home)
            .join("Library")
            .join("Application Support")
            .join("Warfire Asset Studio")
            .join("workspace")
    })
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

fn generate_token_hex() -> Result<String, String> {
    let mut bytes = [0u8; 32];
    File::open("/dev/urandom")
        .and_then(|mut f| f.read_exact(&mut bytes))
        .map_err(|e| format!("系统安全随机源不可用，拒绝启动本地服务: {e}"))?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

fn push_log(buffer: &Arc<Mutex<VecDeque<String>>>, line: &str) {
    if let Ok(mut guard) = buffer.lock() {
        if guard.len() >= LOG_TAIL {
            guard.pop_front();
        }
        guard.push_back(line.chars().take(600).collect());
    }
}

fn sanitize_log_line(line: &str, token: &str) -> String {
    if token.is_empty() {
        line.to_string()
    } else {
        line.replace(token, "<redacted>")
    }
}

struct BackendContext<'a> {
    python: &'a Path,
    backend_dir: &'a Path,
    repo_root: &'a Path,
    token: &'a str,
    parent_pid: u32,
}

fn backend_environment<F>(context: &BackendContext<'_>, lookup: F) -> BTreeMap<OsString, OsString>
where
    F: Fn(&str) -> Option<OsString>,
{
    let mut values = BTreeMap::new();
    for key in INHERITED_BASE_ENV {
        if let Some(value) = lookup(key) {
            if !value.is_empty() {
                values.insert(OsString::from(key), value);
            }
        }
    }
    for key in PASS_THROUGH_ENV {
        if let Some(value) = lookup(key) {
            if !value.is_empty() {
                values.insert(OsString::from(key), value);
            }
        }
    }
    let mut path_parts: Vec<PathBuf> = Vec::new();
    if let Some(parent) = context.python.parent() {
        path_parts.push(parent.to_path_buf());
    }
    for part in ["/usr/bin", "/bin", "/usr/sbin", "/sbin"] {
        path_parts.push(PathBuf::from(part));
    }
    let path = env::join_paths(path_parts).unwrap_or_else(|_| OsString::from("/usr/bin:/bin:/usr/sbin:/sbin"));
    values.insert(OsString::from("PATH"), path);
    if !values.contains_key(&OsString::from("TMPDIR")) {
        values.insert(OsString::from("TMPDIR"), env::temp_dir().into_os_string());
    }
    values.insert(OsString::from("PYTHONPATH"), context.backend_dir.as_os_str().to_os_string());
    values.insert(OsString::from("PYTHONNOUSERSITE"), OsString::from("1"));
    values.insert(OsString::from("PYTHONDONTWRITEBYTECODE"), OsString::from("1"));
    values.insert(OsString::from("PYTHONUNBUFFERED"), OsString::from("1"));
    values.insert(OsString::from("PYTHONUTF8"), OsString::from("1"));
    values.insert(OsString::from("WARFIRE_ASSET_STUDIO_REPO_ROOT"), context.repo_root.as_os_str().to_os_string());
    values.insert(OsString::from("WAS_API_TOKEN"), OsString::from(context.token));
    values.insert(OsString::from("WAS_PARENT_PID"), OsString::from(context.parent_pid.to_string()));
    values
}

fn backend_command(
    python: &Path,
    backend_dir: &Path,
    repo_root: &Path,
    workspace: &Path,
    token: &str,
    parent_pid: u32,
) -> Command {
    let context = BackendContext { python, backend_dir, repo_root, token, parent_pid };
    let environment = backend_environment(&context, |key| env::var_os(key));
    let mut command = Command::new(python);
    command
        .arg("-P")
        .arg("-m")
        .arg(PYTHON_MODULE)
        .arg("--host")
        .arg("127.0.0.1")
        .arg("--port")
        .arg("0")
        .arg("--workspace")
        .arg(workspace)
        .env_clear();
    for (key, value) in environment {
        command.env(key, value);
    }
    command
}

fn sidecar_registry_dir() -> Option<PathBuf> {
    if let Some(raw) = env::var_os("WARFIRE_ASSET_STUDIO_RUN_DIR") {
        if !raw.is_empty() {
            return Some(PathBuf::from(raw));
        }
    }
    env::var_os("HOME").map(|home| {
        PathBuf::from(home)
            .join("Library")
            .join("Application Support")
            .join("Warfire Asset Studio")
            .join("run")
            .join("sidecars")
    })
}

fn write_registration_at(
    directory: &Path,
    pid: u32,
    pgid: u32,
    parent_pid: u32,
    workspace: &Path,
) -> Result<PathBuf, String> {
    fs::create_dir_all(directory).map_err(|e| format!("创建 sidecar 运行目录失败: {e}"))?;
    let payload = serde_json::json!({
        "pid": pid,
        "pgid": pgid,
        "parent_pid": parent_pid,
        "workspace": workspace.to_string_lossy(),
        "started_at": SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0),
    });
    let final_path = directory.join(format!("{pid}.json"));
    let temp_path = directory.join(format!(".{pid}.{}.tmp", std::process::id()));
    let bytes = serde_json::to_vec(&payload).map_err(|e| format!("序列化 sidecar 运行文件失败: {e}"))?;
    let mut options = OpenOptions::new();
    options.create(true).truncate(true).write(true);
    #[cfg(unix)]
    options.mode(0o600);
    let mut file = options.open(&temp_path).map_err(|e| format!("写入 sidecar 运行文件失败: {e}"))?;
    file.write_all(&bytes).map_err(|e| format!("写入 sidecar 运行文件失败: {e}"))?;
    file.sync_all().ok();
    fs::rename(&temp_path, &final_path).map_err(|e| format!("提交 sidecar 运行文件失败: {e}"))?;
    Ok(final_path)
}

fn write_registration(pid: u32, pgid: u32, parent_pid: u32, workspace: &Path) -> Option<PathBuf> {
    let directory = sidecar_registry_dir()?;
    match write_registration_at(&directory, pid, pgid, parent_pid, workspace) {
        Ok(path) => Some(path),
        Err(_) => None,
    }
}

fn terminate_child(child: &mut Child) -> bool {
    let pid = child.id();
    #[cfg(unix)]
    {
        let _ = Command::new("/bin/kill")
            .env_clear()
            .env("PATH", "/bin:/usr/bin")
            .arg("-TERM")
            .arg(format!("-{pid}"))
            .status();
    }
    let deadline = Instant::now() + Duration::from_secs(3);
    let mut leader_exited = false;
    while Instant::now() < deadline {
        if let Ok(Some(_)) = child.try_wait() {
            leader_exited = true;
            break;
        }
        thread::sleep(Duration::from_millis(60));
    }
    if !leader_exited {
        #[cfg(unix)]
        {
            let _ = Command::new("/bin/kill")
                .env_clear()
                .env("PATH", "/bin:/usr/bin")
                .arg("-KILL")
                .arg(format!("-{pid}"))
                .status();
        }
        let _ = child.kill();
        let _ = child.wait();
    }
    // If descendants in the dedicated process group survived their leader,
    // escalate the whole group to SIGKILL as well.
    if !wait_for_group_exit(pid, Duration::from_millis(750)) {
        #[cfg(unix)]
        {
            let _ = Command::new("/bin/kill")
                .env_clear()
                .env("PATH", "/bin:/usr/bin")
                .arg("-KILL")
                .arg(format!("-{pid}"))
                .status();
        }
        return wait_for_group_exit(pid, Duration::from_secs(1));
    }
    true
}

fn wait_for_group_exit(pgid: u32, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    loop {
        #[cfg(unix)]
        {
            let status = Command::new("/bin/kill")
                .env_clear()
                .env("PATH", "/bin:/usr/bin")
                .arg("-0")
                .arg(format!("-{pgid}"))
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();
            if status.map(|s| !s.success()).unwrap_or(true) {
                return true;
            }
        }
        #[cfg(not(unix))]
        {
            return true;
        }
        if Instant::now() >= deadline {
            return false;
        }
        thread::sleep(Duration::from_millis(80));
    }
}

fn spawn_child_monitor(state: StudioState, backend_pid: u32) {
    let _ = thread::Builder::new()
        .name("was-sidecar-monitor".to_string())
        .spawn(move || loop {
            thread::sleep(Duration::from_millis(250));
            let mut guard = state.inner.lock().unwrap_or_else(|p| p.into_inner());
            if guard.child.as_ref().map(|child| child.id()) != Some(backend_pid) {
                break;
            }
            let exit_status = match guard.child.as_mut() {
                Some(child) => child.try_wait(),
                None => break,
            };
            match exit_status {
                Ok(Some(status)) => {
                    guard.child.take();
                    guard.connection = None;
                    if let Some(path) = guard.registration.take() {
                        let _ = fs::remove_file(path);
                    }
                    guard.error = Some(format!("本地后端意外退出：{status}"));
                    break;
                }
                Ok(None) => {}
                Err(error) => {
                    guard.error = Some(format!("检查本地后端状态失败：{error}"));
                    break;
                }
            }
        });
}

pub fn initialize_services(state: StudioState) {
    let result = (|| -> Result<ConnectionInfo, String> {
        let bundled = bundled_repo_root();
        let root = bundled
            .clone()
            .or_else(configured_repo_root)
            .ok_or_else(|| "无法定位 Warfire 仓库或已安装 App 资源；请设置 WARFIRE_ASSET_STUDIO_REPO_ROOT".to_string())?;
        let app_dir = root.join("apps").join(PYTHON_MODULE);
        let backend_dir = app_dir.join("backend");
        let python = if let Some(explicit) = env::var_os("WARFIRE_ASSET_STUDIO_PYTHON") {
            PathBuf::from(explicit)
        } else if bundled.is_some() {
            bundled_runtime_python(&root).ok_or_else(|| format!("自包含 Python 运行时缺失：{}", root.join("runtime/python/bin/python3.13").display()))?
        } else {
            backend_dir.join(".venv").join("bin").join("python")
        };
        if !python.is_file() {
            return Err(format!("缺少 Asset Studio 后端 Python 环境: {}", python.display()));
        }
        let default_workspace = if bundled.is_some() {
            installed_workspace_root().unwrap_or_else(|| root.join("build").join("warfire_asset_studio_workspace"))
        } else {
            root.join("build").join("warfire_asset_studio_workspace")
        };
        let workspace = env::var_os("WARFIRE_ASSET_STUDIO_WORKSPACE")
            .map(PathBuf::from)
            .unwrap_or(default_workspace);
        fs::create_dir_all(&workspace).map_err(|e| format!("创建工作区失败 {}: {e}", workspace.display()))?;
        let token = generate_token_hex()?;
        let parent_pid = std::process::id();
        let mut command = backend_command(&python, &backend_dir, &root, &workspace, &token, parent_pid);
        command
            .current_dir(&workspace)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(unix)]
        {
            command.process_group(0);
        }
        let mut child = command.spawn().map_err(|e| format!("启动本地后端失败: {e}"))?;
        let backend_pid = child.id();
        let pgid = backend_pid;
        let registration = write_registration(backend_pid, pgid, parent_pid, &workspace);
        let log_buffer = Arc::new(Mutex::new(VecDeque::<String>::new()));
        let (tx, rx) = mpsc::channel::<String>();

        let startup_result: Result<ConnectionInfo, String> = (|| {
            let stdout = child.stdout.take().ok_or_else(|| "无法读取后端 stdout".to_string())?;
            let stderr = child.stderr.take().ok_or_else(|| "无法读取后端 stderr".to_string())?;
            let stdout_logs = Arc::clone(&log_buffer);
            let stdout_token = token.clone();
            thread::Builder::new().name("was-backend-stdout".to_string()).spawn(move || {
                for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                    let sanitized = sanitize_log_line(&line, &stdout_token);
                    push_log(&stdout_logs, &sanitized);
                    let _ = tx.send(line);
                }
            }).map_err(|e| format!("启动 stdout 监听失败: {e}"))?;

            let stderr_logs = Arc::clone(&log_buffer);
            let stderr_token = token.clone();
            thread::Builder::new().name("was-backend-stderr".to_string()).spawn(move || {
                for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                    let sanitized = sanitize_log_line(&line, &stderr_token);
                    push_log(&stderr_logs, &sanitized);
                }
            }).map_err(|e| format!("启动 stderr 监听失败: {e}"))?;

            let deadline = Instant::now() + Duration::from_secs(20);
            let mut ready: Option<(String, String, String)> = None;
            while Instant::now() < deadline {
                if let Ok(Some(status)) = child.try_wait() {
                    let tail = log_buffer.lock().map(|g| g.iter().cloned().collect::<Vec<_>>().join(" | ")).unwrap_or_default();
                    return Err(format!("本地后端提前退出（{status}）：{tail}"));
                }
                match rx.recv_timeout(Duration::from_millis(180)) {
                    Ok(line) if line.starts_with("WAS_READY ") => {
                        let payload = line.trim_start_matches("WAS_READY ").trim();
                        if let Ok(value) = serde_json::from_str::<serde_json::Value>(payload) {
                            let url = value.get("url").and_then(|v| v.as_str()).unwrap_or("").to_string();
                            if !url.is_empty() {
                                let ready_token = value.get("token").and_then(|v| v.as_str()).unwrap_or(&token).to_string();
                                let ws = value.get("workspace").and_then(|v| v.as_str()).unwrap_or("").to_string();
                                ready = Some((url, ready_token, ws));
                            }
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
                return Err(format!("等待本地后端就绪超时：{tail}"));
            };
            Ok(ConnectionInfo {
                base_url: url,
                token: ready_token,
                workspace: ws,
                backend_pid,
                source: "tauri-sidecar".to_string(),
            })
        })();

        let connection = match startup_result {
            Ok(connection) => connection,
            Err(error) => {
                let _ = terminate_child(&mut child);
                if let Some(path) = registration.as_ref() {
                    let _ = fs::remove_file(path);
                }
                return Err(error);
            }
        };
        {
            let mut guard = state.inner.lock().unwrap_or_else(|p| p.into_inner());
            guard.connection = Some(connection.clone());
            guard.child = Some(child);
            guard.error = None;
            guard.logs = log_buffer.lock().map(|g| g.clone()).unwrap_or_default();
            guard.registration = registration;
        }
        spawn_child_monitor(state.clone(), backend_pid);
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
    let (child, registration) = {
        let mut guard = state.inner.lock().unwrap_or_else(|p| p.into_inner());
        guard.connection = None;
        (guard.child.take(), guard.registration.take())
    };
    let mut stopped = true;
    if let Some(mut child) = child {
        stopped = terminate_child(&mut child);
    }
    if let Some(path) = registration {
        let _ = fs::remove_file(path);
    }
    ShutdownResult {
        ok: stopped,
        mode: "close".to_string(),
        message: if stopped {
            "本地后端进程组已停止".to_string()
        } else {
            "本地后端进程组未能完全退出，请检查进程残留".to_string()
        },
    }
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
        assert!(root.join("apps").join("warfire_asset_studio").is_dir());
    }

    #[test]
    fn bundled_root_resolves_from_installed_layout() {
        let tmp = std::env::temp_dir().join(format!("was-sidecar-test-{}", std::process::id()));
        let app = tmp.join("Warfire Asset Studio.app");
        let exe = app.join("Contents").join("MacOS").join("warfire-asset-studio");
        let was = app.join("Contents").join("Resources").join("was");
        let backend = was.join("apps").join("warfire_asset_studio").join("backend");
        let resources = was.join("apps").join("warfire_asset_studio").join("resources");
        std::fs::create_dir_all(backend.join("warfire_asset_studio")).unwrap();
        std::fs::create_dir_all(was.join("runtime").join("python").join("bin")).unwrap();
        std::fs::create_dir_all(&resources).unwrap();
        std::fs::create_dir_all(was.join("WarfireAssetStudio")).unwrap();
        std::fs::create_dir_all(was.join("tools").join("art_pipeline")).unwrap();
        std::fs::write(was.join("runtime").join("python").join("bin").join("python3.13"), b"test").unwrap();
        let resolved = bundled_repo_root_from_exe(&exe).expect("bundled root");
        assert!(resolved.ends_with("Resources/was"));
        assert!(bundled_runtime_python(&resolved).is_some());
        let _ = std::fs::remove_dir_all(&tmp);
    }

    #[test]
    fn token_is_64_hex_chars() {
        let token = generate_token_hex().expect("secure random source");
        assert_eq!(token.len(), 64);
        assert!(token.chars().all(|c| c.is_ascii_hexdigit()));
    }

    #[test]
    fn backend_environment_is_allowlisted() {
        let backend = Path::new("/tmp/was/backend");
        let repo = Path::new("/tmp/was");
        let ctx = BackendContext {
            python: Path::new("/tmp/was/runtime/python/bin/python3.13"),
            backend_dir: backend,
            repo_root: repo,
            token: "generated-session-token",
            parent_pid: 4242,
        };
        let fake = |key: &str| -> Option<OsString> {
            match key {
                "HOME" => Some(OsString::from("/Users/test")),
                "WAS_API_TOKEN" => Some(OsString::from("parent-token-must-not-leak")),
                "ARK_API_KEY" => Some(OsString::from("provider-key")),
                "FAL_KEY" => Some(OsString::from("fal-key")),
                "VITE_WAS_TOKEN" => Some(OsString::from("dev-token-must-not-leak")),
                "RANDOM_SECRET" => Some(OsString::from("must-not-pass")),
                "PYTHONPATH" => Some(OsString::from("/tmp/evil")),
                "WARFIRE_ASSET_STUDIO_REPO_ROOT" => Some(OsString::from("/tmp/evil-repo")),
                "WAS_PARENT_PID" => Some(OsString::from("1")),
                _ => None,
            }
        };
        let env_map = backend_environment(&ctx, fake);
        assert_eq!(env_map.get(&OsString::from("WAS_API_TOKEN")), Some(&OsString::from("generated-session-token")));
        assert_eq!(env_map.get(&OsString::from("ARK_API_KEY")), Some(&OsString::from("provider-key")));
        assert_eq!(env_map.get(&OsString::from("FAL_KEY")), Some(&OsString::from("fal-key")));
        assert_eq!(env_map.get(&OsString::from("WAS_PARENT_PID")), Some(&OsString::from("4242")));
        assert_eq!(env_map.get(&OsString::from("PYTHONPATH")), Some(&backend.as_os_str().to_os_string()));
        assert_eq!(env_map.get(&OsString::from("WARFIRE_ASSET_STUDIO_REPO_ROOT")), Some(&repo.as_os_str().to_os_string()));
        assert_eq!(env_map.get(&OsString::from("PYTHONDONTWRITEBYTECODE")), Some(&OsString::from("1")));
        assert!(!env_map.contains_key(&OsString::from("VITE_WAS_TOKEN")));
        assert!(!env_map.contains_key(&OsString::from("RANDOM_SECRET")));
        assert_eq!(env_map.get(&OsString::from("PATH")), Some(&OsString::from("/tmp/was/runtime/python/bin:/usr/bin:/bin:/usr/sbin:/sbin")));
    }

    #[test]
    fn backend_command_uses_env_token_not_cli_argument() {
        let command = backend_command(
            Path::new("/tmp/was/runtime/python/bin/python3.13"),
            Path::new("/tmp/was/backend"),
            Path::new("/tmp/was"),
            Path::new("/tmp/workspace"),
            "secret-token-never-in-argv",
            4242,
        );
        let argv: Vec<String> = command.get_args().map(|arg| arg.to_string_lossy().into_owned()).collect();
        assert!(!argv.join(" ").contains("secret-token-never-in-argv"));
        assert!(argv.windows(2).any(|pair| pair[0] == "-m" && pair[1] == "warfire_asset_studio"));
        assert!(!argv.iter().any(|arg| arg == "--token"));
        let envs: Vec<String> = command
            .get_envs()
            .map(|(key, value)| {
                format!(
                    "{}={}",
                    key.to_string_lossy(),
                    value.map(|item| item.to_string_lossy()).unwrap_or_default()
                )
            })
            .collect();
        assert!(envs.iter().any(|entry| entry == "WAS_API_TOKEN=secret-token-never-in-argv"));
    }

    #[test]
    fn log_redaction_hides_token() {
        let token = "abcdef0123456789";
        let line = format!("WAS_READY {{\"token\":\"{token}\"}}");
        let sanitized = sanitize_log_line(&line, token);
        assert!(!sanitized.contains(token));
        assert!(sanitized.contains("<redacted>"));
    }

    #[test]
    fn registration_file_contains_no_token_and_is_private() {
        let dir = std::env::temp_dir().join(format!("was-registration-test-{}-{}", std::process::id(), Instant::now().elapsed().as_nanos()));
        let workspace = Path::new("/tmp/was workspace");
        let path = write_registration_at(&dir, 12345, 12345, 999, workspace).expect("registration");
        let raw = fs::read_to_string(&path).unwrap();
        assert!(raw.contains("\"pid\":12345"));
        assert!(raw.contains("\"parent_pid\":999"));
        assert!(!raw.contains("token"));
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(fs::metadata(&path).unwrap().permissions().mode() & 0o777, 0o600);
        }
        let _ = fs::remove_dir_all(&dir);
    }

    #[cfg(unix)]
    #[test]
    fn terminate_child_kills_dedicated_process_group() {
        let mut command = Command::new("/bin/sleep");
        command.arg("30").stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        command.process_group(0);
        let mut child = command.spawn().expect("spawn sleep");
        assert!(terminate_child(&mut child));
        assert!(child.try_wait().expect("wait status").is_some());
    }
}
