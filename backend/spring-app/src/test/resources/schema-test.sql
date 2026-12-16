CREATE TABLE IF NOT EXISTS player_account (
    id UUID PRIMARY KEY,
    login_provider VARCHAR(32) NOT NULL,
    provider_subject VARCHAR(160) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    UNIQUE (login_provider, provider_subject)
);

CREATE TABLE IF NOT EXISTS player_profile (
    player_id UUID PRIMARY KEY REFERENCES player_account(id) ON DELETE CASCADE,
    nickname VARCHAR(32) NOT NULL UNIQUE,
    avatar_key TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS game_map (
    map_id VARCHAR(64) NOT NULL,
    revision INTEGER NOT NULL,
    title VARCHAR(120) NOT NULL,
    manifest JSON NOT NULL,
    sha256 CHAR(64) NOT NULL,
    logical_map_hash CHAR(64) NOT NULL,
    presentation_hash CHAR(64) NOT NULL,
    map_root_hash CHAR(64) NOT NULL,
    content_catalog_hash VARCHAR(71) NOT NULL,
    max_slots_per_team SMALLINT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (map_id, revision)
);

CREATE TABLE IF NOT EXISTS game_room (
    id UUID PRIMARY KEY,
    room_code VARCHAR(16) NOT NULL UNIQUE,
    owner_player_id UUID NOT NULL REFERENCES player_account(id),
    status VARCHAR(20) NOT NULL,
    map_id VARCHAR(64) NOT NULL,
    map_revision INTEGER NOT NULL,
    max_players SMALLINT NOT NULL DEFAULT 8,
    team_count SMALLINT NOT NULL DEFAULT 2,
    slots_per_team SMALLINT NOT NULL DEFAULT 4,
    server_instance_id VARCHAR(100),
    server_host VARCHAR(255),
    server_port INTEGER,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    FOREIGN KEY (map_id, map_revision) REFERENCES game_map(map_id, revision)
);

CREATE TABLE IF NOT EXISTS game_room_member (
    room_id UUID NOT NULL REFERENCES game_room(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    seat_no SMALLINT NOT NULL,
    ready BOOLEAN NOT NULL DEFAULT FALSE,
    joined_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (room_id, player_id),
    CONSTRAINT uq_game_room_member_seat UNIQUE (room_id, team_no, seat_no)
);

CREATE TABLE IF NOT EXISTS game_match (
    id UUID PRIMARY KEY,
    room_id UUID NOT NULL REFERENCES game_room(id),
    status VARCHAR(20) NOT NULL,
    protocol_version INTEGER NOT NULL,
    simulation_version VARCHAR(40) NOT NULL,
    game_build VARCHAR(80) NOT NULL,
    ruleset_version VARCHAR(40),
    content_catalog_hash CHAR(71),
    map_id VARCHAR(64) NOT NULL,
    map_revision INTEGER NOT NULL,
    map_sha256 CHAR(64) NOT NULL,
    map_logical_hash CHAR(64),
    map_presentation_hash CHAR(64),
    map_root_hash CHAR(64),
    rng_seed BIGINT NOT NULL,
    tick_rate SMALLINT NOT NULL DEFAULT 20,
    winner_team SMALLINT,
    started_at TIMESTAMP WITH TIME ZONE,
    ended_at TIMESTAMP WITH TIME ZONE,
    replay_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS game_match_player (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    seat_no SMALLINT NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'PLAYER',
    final_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    civilization_id VARCHAR(96),
    civilization_pack_version VARCHAR(32),
    civilization_pack_hash CHAR(71),
    joined_at TIMESTAMP WITH TIME ZONE,
    disconnected_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (match_id, player_id),
    CONSTRAINT uq_test_match_player_seat UNIQUE (match_id, team_no, seat_no)
);

MERGE INTO game_map (
    map_id, revision, title, manifest, sha256, logical_map_hash,
    presentation_hash, map_root_hash, content_catalog_hash, max_slots_per_team, status
) KEY (map_id, revision) VALUES (
    'map.warfire_crossroads', 1, '烽火十字路', '{}',
    '5f973ce4be85aebebae9be574702c5a9a4bcab1bb858d579b21cac1b3b7a679f',
    '4ce9d0a13c6a3e74275a7a1c7e77c3c554c4018246fbd8187dd33502d37e30fe',
    'e186917d5374300c3700d916f5dd371cf6e13337b870cf6e06f5393a34923979',
    '91408f62744f8eae1c1d28fd485470676eb53c7e5dd322dd44cfd2f959df0a3a',
    'sha256:1111111111111111111111111111111111111111111111111111111111111111',
    1,
    'ACTIVE'
);

MERGE INTO game_map (
    map_id, revision, title, manifest, sha256, logical_map_hash,
    presentation_hash, map_root_hash, content_catalog_hash, max_slots_per_team, status
) KEY (map_id, revision) VALUES (
    'map.warfire_grand_frontier', 1, '大战前线', '{}',
    'd46e0706d41249e566a2ad81e534ffd71dd6ac7d8c0bf45ad91943f25337db97',
    '13c44f5ab765881cca2cea871f60c8d90e32c81cb8d19f05db0915fc9b6716c1',
    'ba8b799c6351c1e2c67cdcb62949323de0159c14395a3adfb6f52a8a1bf94014',
    'cadff128263440dee2240a5ab933cf755c9467e0481d31f011d3ce75e4a0b216',
    'sha256:1111111111111111111111111111111111111111111111111111111111111111',
    4,
    'ACTIVE'
);


CREATE TABLE IF NOT EXISTS game_match_result (
    match_id UUID NOT NULL REFERENCES game_match(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    is_winner BOOLEAN NOT NULL,
    stats_json JSON NOT NULL DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (match_id, player_id)
);


CREATE TABLE IF NOT EXISTS replay_asset (
    id UUID PRIMARY KEY,
    match_id UUID NOT NULL UNIQUE REFERENCES game_match(id) ON DELETE CASCADE,
    storage_provider VARCHAR(20) NOT NULL DEFAULT 'ALIYUN_OSS',
    object_key TEXT NOT NULL,
    format_version INTEGER NOT NULL,
    sha256 CHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    duration_ms BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'UPLOADING',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    ready_at TIMESTAMP WITH TIME ZONE
);
