ALTER TABLE game_map
    ADD COLUMN content_catalog_hash VARCHAR(71);

UPDATE game_map
SET content_catalog_hash =
    COALESCE(manifest ->> 'content_catalog_hash', 'sha256:' || repeat('0', 64))
WHERE content_catalog_hash IS NULL;

ALTER TABLE game_map
    ALTER COLUMN content_catalog_hash SET NOT NULL;
