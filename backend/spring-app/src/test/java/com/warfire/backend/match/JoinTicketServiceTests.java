package com.warfire.backend.match;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.UUID;

import org.junit.jupiter.api.Test;

class JoinTicketServiceTests {

	private static final String SECRET = "warfire-test-join-ticket-secret-32-bytes";
	private static final Instant NOW = Instant.parse("2026-12-13T00:00:00Z");
	private static final UUID PLAYER_ID = UUID.fromString("9f24ef15-26f4-4eb5-833f-0c65e40d5908");
	private static final String KNOWN_TICKET = "djF8MXxtYXRjaC50ZXN0fDlmMjRlZjE1LTI2ZjQtNGViNS04MzNmLTBjNjVlNDBkNTkwOHwxfFBMQVlFUnwxNzk3MTIwMTIwfG5vbmNlLTAwMXxzaGEyNTY6Y29udGVudA.HY8ExM4ZUZ6vN6eeRRKz9t-REfYw8mNiJoJqk20wpCQ";

	private final JoinTicketService service = new JoinTicketService(
			SECRET,
			Duration.ofSeconds(120),
			Clock.fixed(NOW, ZoneOffset.UTC));

	@Test
	void issuesAndVerifiesShortLivedTicket() {
		String ticket = service.issueAt("match.test", PLAYER_ID, 1, "PLAYER", "sha256:content", NOW,
				"nonce-001");
		assertThat(ticket).isEqualTo(KNOWN_TICKET);
		JoinTicketClaims claims = service.decodeAndVerify(ticket, "match.test", "sha256:content",
				NOW.plusSeconds(30));
		assertThat(claims.playerId()).isEqualTo(PLAYER_ID);
		assertThat(claims.matchId()).isEqualTo("match.test");
		assertThat(claims.teamId()).isEqualTo(1);
		assertThat(claims.role()).isEqualTo("PLAYER");
		assertThat(claims.expiresAtEpochSeconds()).isEqualTo(NOW.plusSeconds(120).getEpochSecond());
	}

	@Test
	void rejectsTamperedExpiredAndCrossMatchTickets() {
		String ticket = service.issueAt("match.test", PLAYER_ID, 1, "PLAYER", "sha256:content", NOW,
				"nonce-001");
		assertThatThrownBy(() -> service.decodeAndVerify(ticket + "x", "match.test", "sha256:content", NOW))
				.isInstanceOf(IllegalArgumentException.class);
		assertThatThrownBy(() -> service.decodeAndVerify(ticket, "match.other", "sha256:content", NOW))
				.isInstanceOf(IllegalArgumentException.class);
		assertThatThrownBy(() -> service.decodeAndVerify(ticket, "match.test", "sha256:other", NOW))
				.isInstanceOf(IllegalArgumentException.class);
		assertThatThrownBy(() -> service.decodeAndVerify(ticket, "match.test", "sha256:content", NOW.plusSeconds(121)))
				.isInstanceOf(IllegalArgumentException.class);
	}

	@Test
	void issuesReadOnlySpectatorRole() {
		String ticket = service.issueAt("match.test", PLAYER_ID, 1, "SPECTATOR", "sha256:content", NOW,
				"nonce-spectator");
		JoinTicketClaims claims = service.decodeAndVerify(ticket, "match.test", "sha256:content", NOW);
		assertThat(claims.role()).isEqualTo("SPECTATOR");
		assertThat(claims.teamId()).isEqualTo(1);
	}
}
