package com.warfire.backend.auth;

import java.time.Duration;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

	private final PlayerRepository playerRepository;
	private final AuthTokenStore tokenStore;
	private final Duration tokenTtl;

	public AuthController(PlayerRepository playerRepository,
			AuthTokenStore tokenStore,
			@Value("${warfire.auth.token-ttl-seconds:86400}") long tokenTtlSeconds) {
		this.playerRepository = playerRepository;
		this.tokenStore = tokenStore;
		this.tokenTtl = Duration.ofSeconds(tokenTtlSeconds);
	}

	@PostMapping("/guest")
	@ResponseStatus(HttpStatus.CREATED)
	public GuestLoginResponse guest() {
		PlayerIdentity identity = playerRepository.createGuest();
		String token = tokenStore.issue(identity.playerId(), tokenTtl);
		return new GuestLoginResponse(identity.playerId(), identity.nickname(), token, tokenTtl.toSeconds());
	}

	public record GuestLoginResponse(java.util.UUID playerId, String nickname, String accessToken, long expiresInSeconds) {
	}
}
