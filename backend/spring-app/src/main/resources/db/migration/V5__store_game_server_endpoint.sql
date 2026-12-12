ALTER TABLE game_room
    ADD COLUMN server_host VARCHAR(255),
    ADD COLUMN server_port INTEGER;

ALTER TABLE game_room
    ADD CONSTRAINT ck_game_room_server_port
    CHECK (server_port IS NULL OR server_port BETWEEN 1 AND 65535);
