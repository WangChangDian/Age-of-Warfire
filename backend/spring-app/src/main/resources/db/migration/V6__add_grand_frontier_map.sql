UPDATE game_map
SET content_catalog_hash = 'sha256:8da8d6665b6a854b2714565d212ede8700737688abfba49f7b5cddb35b74d0f3';

INSERT INTO game_map (
    map_id,
    revision,
    title,
    manifest,
    sha256,
    logical_map_hash,
    presentation_hash,
    map_root_hash,
    content_catalog_hash,
    status
) VALUES (
    'map.warfire_grand_frontier',
    1,
    '大战前线',
    '{"pack_id":"core.base","content_version":"0.1.0","content_catalog_hash":"sha256:8da8d6665b6a854b2714565d212ede8700737688abfba49f7b5cddb35b74d0f3","map_path":"content/maps/warfire_grand_frontier/map.json","hash_contract_version":1}'::jsonb,
    'd46e0706d41249e566a2ad81e534ffd71dd6ac7d8c0bf45ad91943f25337db97',
    '13c44f5ab765881cca2cea871f60c8d90e32c81cb8d19f05db0915fc9b6716c1',
    'ba8b799c6351c1e2c67cdcb62949323de0159c14395a3adfb6f52a8a1bf94014',
    'cadff128263440dee2240a5ab933cf755c9467e0481d31f011d3ce75e4a0b216',
    'sha256:8da8d6665b6a854b2714565d212ede8700737688abfba49f7b5cddb35b74d0f3',
    'ACTIVE'
) ON CONFLICT (map_id, revision) DO NOTHING;
