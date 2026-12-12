UPDATE game_map
SET content_catalog_hash = 'sha256:37fdc8424d2b81368184390d65a94b33526754a59d65698e78c945276491d812',
    manifest = jsonb_set(
        manifest,
        '{content_catalog_hash}',
        to_jsonb('sha256:37fdc8424d2b81368184390d65a94b33526754a59d65698e78c945276491d812'::text),
        true
    );
