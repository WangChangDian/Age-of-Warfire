CREATE TABLE player_account (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    login_provider VARCHAR(32) NOT NULL,
    provider_subject VARCHAR(160) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_player_account_status CHECK (status IN ('ACTIVE', 'SUSPENDED', 'DELETED')),
    UNIQUE (login_provider, provider_subject)
);

CREATE TABLE player_profile (
    player_id UUID PRIMARY KEY REFERENCES player_account(id) ON DELETE CASCADE,
    nickname VARCHAR(32) NOT NULL,
    avatar_key TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_player_profile_nickname_lower
    ON player_profile (lower(nickname));

CREATE TABLE game_map (
    map_id VARCHAR(64) NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    title VARCHAR(120) NOT NULL,
    manifest JSONB NOT NULL,
    sha256 CHAR(64) NOT NULL,
    logical_map_hash CHAR(64) NOT NULL,
    presentation_hash CHAR(64) NOT NULL,
    map_root_hash CHAR(64) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (map_id, revision),
    CONSTRAINT ck_game_map_status CHECK (status IN ('ACTIVE', 'DEPRECATED', 'DISABLED'))
);

CREATE TABLE game_room (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    room_code VARCHAR(16) NOT NULL UNIQUE,
    owner_player_id UUID NOT NULL REFERENCES player_account(id),
    status VARCHAR(20) NOT NULL,
    map_id VARCHAR(64) NOT NULL,
    map_revision INTEGER NOT NULL,
    max_players SMALLINT NOT NULL DEFAULT 8,
    team_count SMALLINT NOT NULL DEFAULT 2,
    slots_per_team SMALLINT NOT NULL DEFAULT 4,
    server_instance_id VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_game_room_status CHECK (status IN ('OPEN', 'STARTING', 'IN_MATCH', 'CLOSED')),
    CONSTRAINT ck_game_room_max_players CHECK (max_players BETWEEN 2 AND 8),
    CONSTRAINT ck_game_room_team_count CHECK (team_count = 2),
    CONSTRAINT ck_game_room_slots_per_team CHECK (slots_per_team BETWEEN 1 AND 4),
    FOREIGN KEY (map_id, map_revision) REFERENCES game_map(map_id, revision)
);

CREATE INDEX idx_game_room_status_created ON game_room(status, created_at DESC);

CREATE TABLE game_match (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    room_id UUID NOT NULL REFERENCES game_room(id),
    status VARCHAR(20) NOT NULL,
    protocol_version INTEGER NOT NULL CHECK (protocol_version > 0),
    simulation_version VARCHAR(40) NOT NULL,
    game_build VARCHAR(80) NOT NULL,
    ruleset_version VARCHAR(40),
    content_catalog_hash CHAR(64),
    map_id VARCHAR(64) NOT NULL,
    map_revision INTEGER NOT NULL,
    map_sha256 CHAR(64) NOT NULL,
    map_logical_hash CHAR(64),
    map_presentation_hash CHAR(64),
    map_root_hash CHAR(64),
    rng_seed BIGINT NOT NULL,
    tick_rate SMALLINT NOT NULL DEFAULT 20 CHECK (tick_rate > 0),
    winner_team SMALLINT,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    replay_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_game_match_status CHECK (status IN ('CREATED', 'RUNNING', 'ENDED', 'CANCELLED')),
    CONSTRAINT ck_game_match_winner CHECK (winner_team IS NULL OR winner_team IN (1, 2)),
    CONSTRAINT ck_game_match_replay_status CHECK (replay_status IN ('PENDING', 'UPLOADING', 'READY', 'FAILED', 'NOT_REQUIRED')),
    FOREIGN KEY (map_id, map_revision) REFERENCES game_map(map_id, revision)
);

CREATE INDEX idx_game_match_started ON game_match(started_at DESC);
CREATE INDEX idx_game_match_room ON game_match(room_id, created_at DESC);

CREATE TABLE game_match_player (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    seat_no SMALLINT NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'PLAYER',
    final_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    civilization_id VARCHAR(96),
    civilization_pack_version VARCHAR(32),
    civilization_pack_hash CHAR(64),
    joined_at TIMESTAMPTZ,
    disconnected_at TIMESTAMPTZ,
    PRIMARY KEY (match_id, player_id),
    CONSTRAINT uq_game_match_player_seat UNIQUE (match_id, team_no, seat_no),
    CONSTRAINT ck_game_match_player_team CHECK (team_no IN (1, 2)),
    CONSTRAINT ck_game_match_player_seat CHECK (seat_no BETWEEN 1 AND 4),
    CONSTRAINT ck_game_match_player_role CHECK (role IN ('PLAYER', 'SPECTATOR')),
    CONSTRAINT ck_game_match_player_status CHECK (final_status IN ('ACTIVE', 'DISCONNECTED', 'SURRENDERED', 'DEFEATED', 'WINNER'))
);

CREATE TABLE game_match_result (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    is_winner BOOLEAN NOT NULL,
    stats_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (match_id, player_id),
    CONSTRAINT ck_game_match_result_team CHECK (team_no IN (1, 2))
);

CREATE TABLE replay_asset (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    match_id UUID NOT NULL UNIQUE REFERENCES game_match(id) ON DELETE CASCADE,
    storage_provider VARCHAR(20) NOT NULL DEFAULT 'ALIYUN_OSS',
    object_key TEXT NOT NULL,
    format_version INTEGER NOT NULL CHECK (format_version > 0),
    sha256 CHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
    duration_ms BIGINT NOT NULL CHECK (duration_ms >= 0),
    status VARCHAR(20) NOT NULL DEFAULT 'UPLOADING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ready_at TIMESTAMPTZ,
    CONSTRAINT ck_replay_asset_status CHECK (status IN ('UPLOADING', 'READY', 'FAILED', 'QUARANTINED'))
);

CREATE TABLE match_content_pack (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    pack_id VARCHAR(96) NOT NULL,
    pack_type VARCHAR(32) NOT NULL,
    content_version VARCHAR(32) NOT NULL,
    root_hash CHAR(64) NOT NULL,
    PRIMARY KEY (match_id, pack_id)
);
