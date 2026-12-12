# Warfire Spring Boot Control Plane

Spring Boot `4.2.0` modular monolith skeleton for the Warfire business control plane.

- Java target: 17
- PostgreSQL: 16.15 dev baseline
- Redis: DB 11 dev baseline
- Migration: Flyway
- Health: Spring Boot Actuator `/actuator/health`

The service intentionally does not implement unit movement, combat, resource
changes, pathfinding, or match outcome calculation. Those remain in the Godot
Headless Simulation.

Current endpoints:

- `POST /api/v1/auth/guest`
- `GET /api/v1/profile/me`
- `PATCH /api/v1/profile/me`

The HTTP contract is tracked at `contracts/http-openapi.yaml`.

`JoinTicketService` issues short-lived HMAC-SHA256 tickets bound to match,
player, team, role, content catalog hash, expiry and nonce. The Godot Headless
server verifies the same format and rejects reused nonces. Set
`WARFIRE_JOIN_TICKET_SECRET` in non-test environments.

## Validation without external services

```bash
cd backend/spring-app
./mvnw test
```

From the repository root, the dev smoke also starts the service against the
remote development PostgreSQL/Redis, waits for Actuator health, and stops it:

```bash
./tools/run_backend_dev_smoke.sh
```

## Run against the development environment

Never commit connection secrets. Load the local environment file first:

```bash
set -a
source "$HOME/.warfire/dev.env"
set +a
cd backend/spring-app
./mvnw spring-boot:run -Dspring-boot.run.profiles=dev
```

Then check:

```bash
curl -fsS http://127.0.0.1:8080/actuator/health
```

Flyway creates the baseline control-plane tables in `warfire_dev`. The first
migration includes the v1.4 logical/presentation/root map hashes and match
content snapshot fields.
