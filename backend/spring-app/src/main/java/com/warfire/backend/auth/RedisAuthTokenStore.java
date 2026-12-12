package com.warfire.backend.auth;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.time.Duration;
import java.util.Base64;
import java.util.HexFormat;
import java.util.Optional;
import java.util.UUID;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

@Component
@Profile("!test")
public class RedisAuthTokenStore implements AuthTokenStore {

	private static final String KEY_PREFIX = "rts:auth:token:";
	private static final SecureRandom SECURE_RANDOM = new SecureRandom();

	private final StringRedisTemplate redis;

	public RedisAuthTokenStore(StringRedisTemplate redis) {
		this.redis = redis;
	}

	@Override
	public String issue(UUID playerId, Duration ttl) {
		byte[] tokenBytes = new byte[32];
		SECURE_RANDOM.nextBytes(tokenBytes);
		String token = Base64.getUrlEncoder().withoutPadding().encodeToString(tokenBytes);
		redis.opsForValue().set(key(token), playerId.toString(), ttl);
		return token;
	}

	@Override
	public Optional<UUID> resolve(String token) {
		if (token == null || token.isBlank()) {
			return Optional.empty();
		}
		String playerId = redis.opsForValue().get(key(token));
		if (playerId == null) {
			return Optional.empty();
		}
		try {
			return Optional.of(UUID.fromString(playerId));
		} catch (IllegalArgumentException ex) {
			return Optional.empty();
		}
	}

	@Override
	public void revoke(String token) {
		if (token != null && !token.isBlank()) {
			redis.delete(key(token));
		}
	}

	private String key(String token) {
		try {
			MessageDigest digest = MessageDigest.getInstance("SHA-256");
			return KEY_PREFIX + HexFormat.of().formatHex(digest.digest(token.getBytes(StandardCharsets.UTF_8)));
		} catch (NoSuchAlgorithmException ex) {
			throw new IllegalStateException("SHA-256 unavailable", ex);
		}
	}
}
