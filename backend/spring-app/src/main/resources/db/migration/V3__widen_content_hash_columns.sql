ALTER TABLE game_match
    ALTER COLUMN content_catalog_hash TYPE VARCHAR(71);

ALTER TABLE game_match_player
    ALTER COLUMN civilization_pack_hash TYPE VARCHAR(71);
