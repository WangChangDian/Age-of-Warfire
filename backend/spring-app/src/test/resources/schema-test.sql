CREATE TABLE IF NOT EXISTS player_account (
    id UUID PRIMARY KEY,
    login_provider VARCHAR(32) NOT NULL,
    provider_subject VARCHAR(160) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    UNIQUE (login_provider, provider_subject)
);

CREATE TABLE IF NOT EXISTS player_profile (
    player_id UUID PRIMARY KEY REFERENCES player_account(id) ON DELETE CASCADE,
    nickname VARCHAR(32) NOT NULL UNIQUE,
    avatar_key TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
);
