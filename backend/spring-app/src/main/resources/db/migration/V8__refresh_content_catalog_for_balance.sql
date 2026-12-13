UPDATE game_map
SET content_catalog_hash = 'sha256:f9a3f12f737eb3078d30231c2d03d136482ba987112e33acfef6951d1f90d797',
    manifest = jsonb_set(
        manifest,
        '{content_catalog_hash}',
        to_jsonb('sha256:f9a3f12f737eb3078d30231c2d03d136482ba987112e33acfef6951d1f90d797'::text),
        true
    );
