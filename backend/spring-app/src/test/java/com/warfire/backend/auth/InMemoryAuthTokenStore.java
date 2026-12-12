package com.warfire.backend.auth;

import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public class InMemoryAuthTokenStore implements AuthTokenStore {

	private record Entry(UUID playerId, Instant expiresAt) {
	}

	private final Map<String, Entry> tokens = new ConcurrentHashMap<>();

	@Override
	public String issue(UUID playerId, Duration ttl) {
		String token = UUID.randomUUID().toString();
		tokens.put(token, new Entry(playerId, Instant.now().plus(ttl)));
		return token;
	}

	@Override
	public Optional<UUID> resolve(String token) {
		Entry entry = tokens.get(token);
		if (entry == null || entry.expiresAt().isBefore(Instant.now())) {
			tokens.remove(token);
			return Optional.empty();
		}
		return Optional.of(entry.playerId());
	}

	@Override
	public void revoke(String token) {
		tokens.remove(token);
	}
}
