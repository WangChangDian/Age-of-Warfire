package com.warfire.backend.match;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.Map;
import java.util.LinkedHashMap;
import java.util.UUID;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import com.warfire.backend.auth.AuthTokenStore;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

import com.warfire.backend.auth.TestAuthConfiguration;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("test")
@Import(TestAuthConfiguration.class)
class MatchResultIntegrationTests {

	private static final String TOKEN = "warfire-test-internal-result-token-32-bytes";

	@LocalServerPort
	int port;

	@Autowired
	JdbcTemplate jdbc;

	@Autowired
	AuthTokenStore tokenStore;

	private UUID matchId;
	private UUID roomId;
	private UUID playerOne;
	private UUID playerTwo;

	@BeforeEach
	void setUp() {
		matchId = UUID.randomUUID();
		roomId = UUID.randomUUID();
		playerOne = UUID.randomUUID();
		playerTwo = UUID.randomUUID();
		jdbc.update("INSERT INTO player_account (id, login_provider, provider_subject) VALUES (?, 'GUEST', ?)", playerOne, "guest:result:" + playerOne);
		jdbc.update("INSERT INTO player_account (id, login_provider, provider_subject) VALUES (?, 'GUEST', ?)", playerTwo, "guest:result:" + playerTwo);
		jdbc.update("""
				INSERT INTO game_room (
					id, room_code, owner_player_id, status, map_id, map_revision,
					max_players, team_count, slots_per_team, server_host, server_port
				) VALUES (?, ?, ?, 'IN_MATCH', 'map.warfire_crossroads', 1, 2, 2, 1, '127.0.0.1', 17777)
				""", roomId, "R" + roomId.toString().substring(0, 7), playerOne);
		jdbc.update("""
				INSERT INTO game_match (
					id, room_id, status, protocol_version, simulation_version, game_build,
					ruleset_version, content_catalog_hash, map_id, map_revision, map_sha256,
					map_logical_hash, map_presentation_hash, map_root_hash, rng_seed, tick_rate, started_at
				) VALUES (?, ?, 'RUNNING', 1, '0.1.2', 'test', 'v1.4-p1',
					'sha256:1111111111111111111111111111111111111111111111111111111111111111',
					'map.warfire_crossroads', 1,
					'5f973ce4be85aebebae9be574702c5a9a4bcab1bb858d579b21cac1b3b7a679f',
					'4ce9d0a13c6a3e74275a7a1c7e77c3c554c4018246fbd8187dd33502d37e30fe',
					'e186917d5374300c3700d916f5dd371cf6e13337b870cf6e06f5393a34923979',
					'91408f62744f8eae1c1d28fd485470676eb53c7e5dd322dd44cfd2f959df0a3a',
					1, 20, now())
				""", matchId, roomId);
		jdbc.update("INSERT INTO game_match_player (match_id, player_id, team_no, seat_no) VALUES (?, ?, 1, 1)", matchId, playerOne);
		jdbc.update("INSERT INTO game_match_player (match_id, player_id, team_no, seat_no) VALUES (?, ?, 2, 1)", matchId, playerTwo);
	}

	@Test
	void recordsWinnerClosesRoomAndIsIdempotent() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		Map<String, Object> body = Map.of(
				"winner_team_id", 1,
				"tick", 1234,
				"state_hash", "sha256:abc",
				"replay_path", "user://network_match_replay.json",
				"replay_sha256", "a".repeat(64),
				"replay_size_bytes", 2048,
				"replay_duration_ms", 61700,
				"replay_format_version", 1);
		@SuppressWarnings("unchecked")
		Map<String, Object> response = client.post()
				.uri("/internal/v1/matches/{matchId}/result", matchId)
				.header(HttpHeaders.AUTHORIZATION, "")
				.header("X-Warfire-Internal-Token", TOKEN)
				.contentType(MediaType.APPLICATION_JSON)
				.body(body)
				.retrieve()
				.body(Map.class);
		assertThat(response).containsEntry("status", "ENDED").containsEntry("winnerTeamId", 1);
		assertThat(jdbc.queryForObject("SELECT status FROM game_match WHERE id = ?", String.class, matchId)).isEqualTo("ENDED");
		assertThat(jdbc.queryForObject("SELECT status FROM game_room WHERE id = ?", String.class, roomId)).isEqualTo("CLOSED");
		assertThat(jdbc.queryForObject("SELECT final_status FROM game_match_player WHERE match_id = ? AND player_id = ?", String.class, matchId, playerOne)).isEqualTo("WINNER");
		assertThat(jdbc.queryForObject("SELECT final_status FROM game_match_player WHERE match_id = ? AND player_id = ?", String.class, matchId, playerTwo)).isEqualTo("DEFEATED");
		assertThat(jdbc.queryForObject("SELECT count(*) FROM game_match_result WHERE match_id = ?", Integer.class, matchId)).isEqualTo(2);
		assertThat(jdbc.queryForObject("SELECT status FROM replay_asset WHERE match_id = ?", String.class, matchId)).isEqualTo("READY");
		assertThat(jdbc.queryForObject("SELECT size_bytes FROM replay_asset WHERE match_id = ?", Long.class, matchId)).isEqualTo(2048L);
		String accessToken = tokenStore.issue(playerOne, java.time.Duration.ofHours(1));
		@SuppressWarnings("unchecked")
		Map<String, Object> replay = client.get()
				.uri("/api/v1/matches/{matchId}/replay", matchId)
				.header("Authorization", "Bearer " + accessToken)
				.retrieve()
				.body(Map.class);
		assertThat(replay).containsEntry("status", "READY").containsEntry("downloadAvailable", false);
		assertThat(replay).containsEntry("sizeBytes", 2048);
		String outsiderToken = tokenStore.issue(UUID.randomUUID(), java.time.Duration.ofHours(1));
		assertThatThrownBy(() -> client.get()
				.uri("/api/v1/matches/{matchId}/replay", matchId)
				.header("Authorization", "Bearer " + outsiderToken)
				.retrieve().toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Forbidden.class);

		@SuppressWarnings("unchecked")
		Map<String, Object> repeated = client.post()
				.uri("/internal/v1/matches/{matchId}/result", matchId)
				.header("X-Warfire-Internal-Token", TOKEN)
				.contentType(MediaType.APPLICATION_JSON)
				.body(body)
				.retrieve()
				.body(Map.class);
		assertThat(repeated).containsEntry("status", "ENDED");
		assertThatThrownBy(() -> client.post()
				.uri("/internal/v1/matches/{matchId}/result", matchId)
				.header("X-Warfire-Internal-Token", "wrong-token-32-bytes")
				.contentType(MediaType.APPLICATION_JSON)
				.body(body)
				.retrieve().toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Unauthorized.class);
	}

	@Test
	void unauthorizedInternalCallbackIsRejected() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		assertThatThrownBy(() -> client.post()
				.uri("/internal/v1/matches/{matchId}/result", matchId)
				.header("X-Warfire-Internal-Token", "wrong-token-32-bytes")
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of("winner_team_id", 1, "tick", 1, "state_hash", "sha256:abc"))
				.retrieve().toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Unauthorized.class);
	}

	@Test
	void recordsTimeLimitDrawWithoutWinner() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		Map<String, Object> body = new LinkedHashMap<>();
		body.put("winner_team_id", null);
		body.put("tick", 3600);
		body.put("state_hash", "sha256:draw");
		body.put("reason", "TIME_LIMIT");
		@SuppressWarnings("unchecked")
		Map<String, Object> response = client.post()
				.uri("/internal/v1/matches/{matchId}/result", matchId)
				.header("X-Warfire-Internal-Token", TOKEN)
				.contentType(MediaType.APPLICATION_JSON)
				.body(body)
				.retrieve()
				.body(Map.class);
		assertThat(response).containsEntry("status", "ENDED");
		assertThat(response.get("winnerTeamId")).isNull();
		assertThat(jdbc.queryForObject("SELECT winner_team FROM game_match WHERE id = ?", Integer.class, matchId)).isNull();
		assertThat(jdbc.queryForObject("SELECT final_status FROM game_match_player WHERE match_id = ? AND player_id = ?", String.class, matchId, playerOne)).isEqualTo("DEFEATED");
		assertThat(jdbc.queryForObject("SELECT final_status FROM game_match_player WHERE match_id = ? AND player_id = ?", String.class, matchId, playerTwo)).isEqualTo("DEFEATED");
		assertThat(jdbc.queryForObject("SELECT count(*) FROM game_match_result WHERE match_id = ? AND is_winner = false", Integer.class, matchId)).isEqualTo(2);
	}
}
