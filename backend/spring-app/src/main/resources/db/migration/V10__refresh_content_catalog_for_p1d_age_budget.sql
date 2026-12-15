UPDATE game_map
SET content_catalog_hash = 'sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913',
    manifest = jsonb_set(
        jsonb_set(
            manifest,
            '{content_catalog_hash}',
            to_jsonb('sha256:c516d5d1b548e675be80c33cc5963cfcce64c7e97879b591fef22865c9bd1913'::text),
            true
        ),
        '{content_version}',
        to_jsonb('0.2.1'::text),
        true
    );
