UPDATE game_map
SET content_catalog_hash = 'sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe',
    manifest = jsonb_set(
        jsonb_set(
            manifest,
            '{content_catalog_hash}',
            to_jsonb('sha256:0ba3248b5f54ce7976cf0eb8bec89c1d98b31a829e1e77156cdb1c6698bcc8fe'::text),
            true
        ),
        '{content_version}',
        to_jsonb('0.2.0'::text),
        true
    );
