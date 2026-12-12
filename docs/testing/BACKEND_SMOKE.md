# Spring Boot 控制面 Smoke

## 覆盖范围

- Spring Boot 4.2.0 上下文启动。
- Flyway 基线迁移。
- PostgreSQL 与 Redis Actuator 健康检查。
- 游客身份创建与 Redis 短期 Token 签发。
- 未携带 Bearer 时返回 401。
- Bearer 鉴权后读取个人资料。
- 修改昵称并读取更新结果。

## 自动验证

```bash
cd backend/spring-app
./mvnw test
cd ../..
./tools/run_backend_dev_smoke.sh
```

`run_backend_dev_smoke.sh` 会：

1. 从 `~/.warfire/dev.env` 读取连接变量，不输出密码。
2. 启动 `dev` Profile。
3. 等待 `/actuator/health`。
4. 执行游客登录、401 检查、资料读取和昵称修改。
5. 停止本地后端进程。

## 当前结果

- Maven 测试：4 项通过（含固定向量 Join Ticket 正负测试）。
- Actuator：总体 `UP`，PostgreSQL `UP`，Redis `UP`。
- API Smoke：游客登录 `201`、未授权 `401`、资料读取/修改 `200`。
- Flyway：`V1__baseline_control_plane.sql` 已成功应用。

## 安全边界

- 原始访问 Token 只返回客户端一次；Redis Key 使用 Token 的 SHA-256，不存储明文 Token。
- 当前是开发游客登录，不是正式账号体系。
- Join Ticket Secret 必须来自 `WARFIRE_JOIN_TICKET_SECRET`；本地 smoke 脚本提供开发默认值，生产不得复用。
- `~/.warfire/dev.env`、数据库密码和 Redis 密码不得入库。
