package com.warfire.backend.match;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.UUID;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class JoinTicketService {

	private static final String HMAC_ALGORITHM = "HmacSHA256";
	private static final int PROTOCOL_VERSION = 1;

	private final byte[] secret;
	private final Duration ttl;
	private final Clock clock;

	@Autowired
	public JoinTicketService(
			@Value("${warfire.join-ticket.secret}") String secret,
			@Value("${warfire.join-ticket.ttl-seconds:120}") long ttlSeconds) {
		this(secret, Duration.ofSeconds(ttlSeconds), Clock.systemUTC());
	}

	JoinTicketService(String secret, Duration ttl, Clock clock) {
		if (secret == null || secret.length() < 24) {
			throw new IllegalArgumentException("join ticket secret must contain at least 24 characters");
		}
		this.secret = secret.getBytes(StandardCharsets.UTF_8);
		this.ttl = ttl;
		this.clock = clock;
	}

	public String issue(String matchId, UUID playerId, int teamId, String role, String contentCatalogHash) {
		return issueAt(matchId, playerId, teamId, role, contentCatalogHash, clock.instant(), UUID.randomUUID().toString());
	}

	String issueAt(String matchId, UUID playerId, int teamId, String role, String contentCatalogHash,
			Instant issuedAt, String nonce) {
		validateField(matchId, "matchId");
		validateField(role, "role");
		validateField(contentCatalogHash, "contentCatalogHash");
		validateField(nonce, "nonce");
		if (teamId < 1 || teamId > 2) {
			throw new IllegalArgumentException("teamId must be 1 or 2");
		}
		if (!role.equals("PLAYER") && !role.equals("SPECTATOR")) {
			throw new IllegalArgumentException("role must be PLAYER or SPECTATOR");
		}
		long expiresAt = issuedAt.plus(ttl).getEpochSecond();
		String payload = String.join("|",
				"v1",
				Integer.toString(PROTOCOL_VERSION),
				matchId,
				playerId.toString(),
				Integer.toString(teamId),
				role,
				Long.toString(expiresAt),
				nonce,
				contentCatalogHash);
		byte[] payloadBytes = payload.getBytes(StandardCharsets.UTF_8);
		byte[] signature = hmac(payloadBytes);
		return base64Url(payloadBytes) + "." + base64Url(signature);
	}

	JoinTicketClaims decodeAndVerify(String ticket, String expectedMatchId, String expectedContentCatalogHash,
			Instant now) {
		String[] parts = ticket == null ? new String[0] : ticket.split("\\.", -1);
		if (parts.length != 2) {
			throw new IllegalArgumentException("invalid join ticket format");
		}
		byte[] payloadBytes = decodeBase64Url(parts[0]);
		byte[] suppliedSignature = decodeBase64Url(parts[1]);
		byte[] expectedSignature = hmac(payloadBytes);
		if (!MessageDigest.isEqual(suppliedSignature, expectedSignature)) {
			throw new IllegalArgumentException("join ticket signature invalid");
		}
		String[] fields = new String(payloadBytes, StandardCharsets.UTF_8).split("\\|", -1);
		if (fields.length != 9 || !fields[0].equals("v1")) {
			throw new IllegalArgumentException("join ticket payload invalid");
		}
		JoinTicketClaims claims = new JoinTicketClaims(
				Integer.parseInt(fields[1]),
				fields[2],
				UUID.fromString(fields[3]),
				Integer.parseInt(fields[4]),
				fields[5],
				Long.parseLong(fields[6]),
				fields[7],
				fields[8]);
		if (claims.protocolVersion() != PROTOCOL_VERSION) {
			throw new IllegalArgumentException("join ticket protocol mismatch");
		}
		if (!claims.matchId().equals(expectedMatchId)) {
			throw new IllegalArgumentException("join ticket match mismatch");
		}
		if (!claims.contentCatalogHash().equals(expectedContentCatalogHash)) {
			throw new IllegalArgumentException("join ticket content mismatch");
		}
		if (claims.expiresAtEpochSeconds() < now.getEpochSecond()) {
			throw new IllegalArgumentException("join ticket expired");
		}
		return claims;
	}

	private byte[] hmac(byte[] payload) {
		try {
			Mac mac = Mac.getInstance(HMAC_ALGORITHM);
			mac.init(new SecretKeySpec(secret, HMAC_ALGORITHM));
			return mac.doFinal(payload);
		} catch (GeneralSecurityException ex) {
			throw new IllegalStateException("HMAC unavailable", ex);
		}
	}

	private static String base64Url(byte[] bytes) {
		return Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
	}

	private static byte[] decodeBase64Url(String value) {
		return Base64.getUrlDecoder().decode(value);
	}

	private static void validateField(String value, String name) {
		if (value == null || value.isBlank() || value.contains("|") || value.contains("\n") || value.contains("\r")) {
			throw new IllegalArgumentException(name + " contains an invalid value");
		}
	}
}
