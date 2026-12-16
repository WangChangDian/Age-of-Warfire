ALTER TABLE game_map
    ADD COLUMN max_slots_per_team SMALLINT;

UPDATE game_map
SET max_slots_per_team = 1
WHERE map_id = 'map.warfire_crossroads' AND revision = 1;

UPDATE game_map
SET max_slots_per_team = 4
WHERE map_id = 'map.warfire_grand_frontier' AND revision = 1;

ALTER TABLE game_map
    ALTER COLUMN max_slots_per_team SET NOT NULL;

ALTER TABLE game_map
    ADD CONSTRAINT ck_game_map_max_slots_per_team
    CHECK (max_slots_per_team BETWEEN 1 AND 4);
