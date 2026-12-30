# WAS 本地开发与审计
每个任务有独立工作区，使用 /workspace/Age-of-Warfire 现有检出。除非用户明确要求，不创建 Git worktree。先阅读仓库 AGENTS.md 和 apps/warfire_asset_studio/README.md。检查 git status 和当前版本，保留现有改动。仅在依赖缺失或锁文件更新时重跑环境的安装脚本。不要在启动时自行换分支或覆盖文件。

## 启动本机调试
仅在需要 WAS 工作台时启动。检查 19421、1420 是否空闲，有同一任务的现有服务时优先复用，不要终止其他服务。服务只监听回环地址。以下命令在同一个 Bash 会话执行。令牌每次生成且不写入配置、不打印。新会话默认使用独立的临时工作目录，若需接续指定项目，用该项目的 WAS_WORKSPACE 替换临时目录。进程和会话令牌不会随快照恢复。

```bash
mkdir -p /workspace/scratch
cd /workspace/Age-of-Warfire/apps/warfire_asset_studio
samples=/workspace/Age-of-Warfire/WarfireAssetStudio/测试GLB模型/古埃及/士兵
export WAS_R5_TEXTURED_MESH="$samples/textured_mesh.glb" WAS_R9_TEXTURED_MESH="$samples/textured_mesh.glb"
export WAS_R5_WHITE_MESH="$samples/white_mesh.glb" WAS_R9_WHITE_MESH="$samples/white_mesh.glb"
export WAS_BLENDER_PATH="$(command -v blender)" WAS_GODOT_PATH="$(command -v godot)"
export WAS_PORT=19421
export WAS_API_TOKEN="$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_hex(24))')"
export WAS_WORKSPACE="$(mktemp -d /workspace/scratch/was-session.XXXXXXXX)"
scripts/run_backend.sh >"$WAS_WORKSPACE/backend.log" 2>&1 &
was_backend_pid=$!
scripts/run_frontend.sh >"$WAS_WORKSPACE/frontend.log" 2>&1 &
was_frontend_pid=$!
```

确认前端 HTML、后端健康状态、关闭付费云和有鉴权的模板读取均成功。

```bash
backend/.venv/bin/python - <<'PY'
import httpx, os, time
with httpx.Client(trust_env=False, timeout=5) as c:
    url = "http://127.0.0.1:" + os.environ["WAS_PORT"] + "/api/"
    for attempt in range(60):
        try:
            health = c.get(url + "health").raise_for_status().json()
            front = c.get("http://127.0.0.1:1420/").raise_for_status()
            break
        except httpx.HTTPError:
            if attempt == 59: raise
            time.sleep(0.5)
    assert health["ok"] and not health["paid_cloud_enabled"] and "src/main.ts" in front.text
    auth = {"Authorization": "Bearer " + os.environ["WAS_API_TOKEN"]}
    templates = c.get(url + "templates", headers=auth).raise_for_status().json()
    assert templates["rig_templates"] and templates["actions"]
    print("WAS_OK", health["version"], len(templates["actions"]))
PY
```

若失败，检查上述工作目录里的 backend.log、frontend.log，注意脱敏。结束调试后只停止本任务启动的服务。不要把临时令牌存进仓库。

## 开发检查
在同一目录、使用上面的样本和工具环境变量。环境探测与测试分开判断。
```bash
scripts/warfire-asset-studio --workspace "$WAS_WORKSPACE" probe
PYTHONPATH=backend:backend/tests backend/.venv/bin/python -m unittest -v \
  test_p2_batch.P2PrecheckAndApiTests test_round10_topology_contract \
  test_round10_supervision_contract test_supervision_environment.OptionalToolProbeTests \
  test_supervision_environment.TemplateLoaderTests test_p4_generation
```

测试样本来自 WarfireAssetStudio/测试GLB模型，原件只读，导入或处理用副本。不要自动发起付费调用或上传素材。Linux 上已有的 Blender 和 Godot 供诊断用，先核对实际版本，不单凭就绪标记判断。正式交付仍需 Apple Silicon Mac、Blender 5.3.1 和 Godot 4.8，运行 scripts/run_tests.sh 并单独复验桌面包。缺少 UniRig 或 Kimodo 不影响内置模板检查。
