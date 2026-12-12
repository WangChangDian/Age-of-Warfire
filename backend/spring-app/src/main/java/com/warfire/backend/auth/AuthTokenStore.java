package com.warfire.backend.auth;

import java.time.Duration;
import java.util.Optional;
import java.util.UUID;

public interface AuthTokenStore {

	String issue(UUID playerId, Duration ttl);

	Optional<UUID> resolve(String token);

	void revoke(String token);
}
