CREATE TABLE game_room_member (
    room_id UUID NOT NULL REFERENCES game_room(id) ON DELETE CASCADE,
    player_id UUID NOT NULL REFERENCES player_account(id),
    team_no SMALLINT NOT NULL,
    seat_no SMALLINT NOT NULL,
    ready BOOLEAN NOT NULL DEFAULT FALSE,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (room_id, player_id),
    CONSTRAINT uq_game_room_member_seat UNIQUE (room_id, team_no, seat_no),
    CONSTRAINT ck_game_room_member_team CHECK (team_no IN (1, 2)),
    CONSTRAINT ck_game_room_member_seat CHECK (seat_no BETWEEN 1 AND 4)
);

CREATE INDEX idx_game_room_member_player ON game_room_member(player_id);

INSERT INTO game_map (
    map_id,
    revision,
    title,
    manifest,
    sha256,
    logical_map_hash,
    presentation_hash,
    map_root_hash,
    status
) VALUES (
    'map.warfire_crossroads',
    1,
    '烽火十字路',
    '{"pack_id":"core.base","content_version":"0.1.0","content_catalog_hash":"sha256:aee174195067e196cbd5ac1751f767bc08fcb054bee894e13bbeee880ba2a16b","map_path":"content/maps/warfire_crossroads/map.json","hash_contract_version":1}'::jsonb,
    '5f973ce4be85aebebae9be574702c5a9a4bcab1bb858d579b21cac1b3b7a679f',
    '4ce9d0a13c6a3e74275a7a1c7e77c3c554c4018246fbd8187dd33502d37e30fe',
    'e186917d5374300c3700d916f5dd371cf6e13337b870cf6e06f5393a34923979',
    '91408f62744f8eae1c1d28fd485470676eb53c7e5dd322dd44cfd2f959df0a3a',
    'ACTIVE'
) ON CONFLICT (map_id, revision) DO NOTHING;
