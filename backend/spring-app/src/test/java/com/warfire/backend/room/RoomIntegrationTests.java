package com.warfire.backend.room;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.Map;
import java.util.UUID;

import com.warfire.backend.auth.TestAuthConfiguration;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("test")
@Import(TestAuthConfiguration.class)
class RoomIntegrationTests {

	@LocalServerPort
	int port;

	@Autowired
	JdbcTemplate jdbc;

	@Test
	void twoPlayersCreateJoinReadyAndStartWithIndependentTickets() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		Guest owner = guest(client);
		Guest second = guest(client);
		Guest spectator = guest(client);

		@SuppressWarnings("unchecked")
		Map<String, Object> room = client.post()
				.uri("/api/v1/rooms")
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of(
						"mapId", "map.warfire_crossroads",
						"mapRevision", 1,
						"slotsPerTeam", 1))
				.retrieve()
				.body(Map.class);
		UUID roomId = UUID.fromString((String) room.get("id"));
		assertThat(room).containsEntry("status", "OPEN");
		assertThat((java.util.List<?>) room.get("members")).hasSize(1);

		@SuppressWarnings("unchecked")
		Map<String, Object> joined = client.post()
				.uri("/api/v1/rooms/{roomId}/join", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(second.token()))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of())
				.retrieve()
				.body(Map.class);
		assertThat((java.util.List<?>) joined.get("members")).hasSize(2);

		ready(client, owner.token(), roomId);
		ready(client, second.token(), roomId);

		assertThatThrownBy(() -> client.get()
				.uri("/api/v1/rooms/{roomId}/spectator-ticket", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(spectator.token()))
				.retrieve()
				.toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Conflict.class);

		@SuppressWarnings("unchecked")
		Map<String, Object> started = client.post()
				.uri("/api/v1/rooms/{roomId}/start", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.retrieve()
				.body(Map.class);
		UUID matchId = UUID.fromString((String) started.get("matchId"));
		assertThat(started).containsEntry("matchStatus", "RUNNING");
		assertThat((String) started.get("joinTicket")).isNotBlank();

		@SuppressWarnings("unchecked")
		Map<String, Object> secondTicket = client.get()
				.uri("/api/v1/rooms/{roomId}/join-ticket", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(second.token()))
				.retrieve()
				.body(Map.class);
		assertThat(secondTicket).containsEntry("matchId", matchId.toString());
		assertThat(secondTicket).containsEntry("protocolVersion", 1);
		assertThat((String) secondTicket.get("joinTicket")).isNotBlank();

		@SuppressWarnings("unchecked")
		Map<String, Object> spectatorTicket = client.get()
				.uri("/api/v1/rooms/{roomId}/spectator-ticket", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(spectator.token()))
				.retrieve()
				.body(Map.class);
		assertThat(spectatorTicket).containsEntry("matchId", matchId.toString());
		assertThat(spectatorTicket).containsEntry("role", "SPECTATOR");
		assertThat((String) spectatorTicket.get("joinTicket")).isNotBlank();

		assertThatThrownBy(() -> client.post()
				.uri("/api/v1/rooms/{roomId}/start", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.retrieve()
				.toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Conflict.class);
	}

	@Test
	void businessErrorsUseOpenApiErrorResponse() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		Guest owner = guest(client);

		assertThatThrownBy(() -> client.post()
				.uri("/api/v1/rooms")
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of("mapId", "map.not_found", "mapRevision", 1, "slotsPerTeam", 1))
				.retrieve()
				.toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.NotFound.class)
				.satisfies(error -> assertThat(((HttpClientErrorException) error).getResponseBodyAsString())
						.contains("\"error\":\"MAP_NOT_FOUND\""));

		createRoom(client, owner.token());

		assertThatThrownBy(() -> client.post()
				.uri("/api/v1/rooms")
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of("mapId", "map.warfire_crossroads", "mapRevision", 1, "slotsPerTeam", 1))
				.retrieve()
				.toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Conflict.class)
				.satisfies(error -> assertThat(((HttpClientErrorException) error).getResponseBodyAsString())
						.contains("\"error\":\"ALREADY_IN_ROOM\""));

		assertThatThrownBy(() -> client.post()
				.uri("/api/v1/rooms")
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of())
				.retrieve()
				.toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.BadRequest.class)
				.satisfies(error -> assertThat(((HttpClientErrorException) error).getResponseBodyAsString())
						.contains("\"error\":\"BAD_REQUEST\""));
	}

	@Test
	void rejectsSlotsBeyondMapSpawnCapacityOnCreateAndStart() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);

		for (int slots : new int[] {2, 3, 4}) {
			Guest guest = guest(client);
			assertThatThrownBy(() -> client.post()
					.uri("/api/v1/rooms")
					.header(HttpHeaders.AUTHORIZATION, bearer(guest.token()))
					.contentType(MediaType.APPLICATION_JSON)
					.body(Map.of(
							"mapId", "map.warfire_crossroads",
							"mapRevision", 1,
							"slotsPerTeam", slots))
					.retrieve()
					.toBodilessEntity())
					.isInstanceOf(HttpClientErrorException.Conflict.class)
					.satisfies(error -> assertThat(((HttpClientErrorException) error).getResponseBodyAsString())
							.contains("\"error\":\"MAP_SLOTS_UNSUPPORTED\""));
		}

		for (int slots : new int[] {1, 2, 3, 4}) {
			Guest guest = guest(client);
			@SuppressWarnings("unchecked")
			Map<String, Object> room = client.post()
					.uri("/api/v1/rooms")
					.header(HttpHeaders.AUTHORIZATION, bearer(guest.token()))
					.contentType(MediaType.APPLICATION_JSON)
					.body(Map.of(
							"mapId", "map.warfire_grand_frontier",
							"mapRevision", 1,
							"slotsPerTeam", slots))
					.retrieve()
					.body(Map.class);
			assertThat(room).containsEntry("mapId", "map.warfire_grand_frontier");
			assertThat(room).containsEntry("slotsPerTeam", slots);
			assertThat(room).containsEntry("maxPlayers", slots * 2);
		}

		Guest owner = guest(client);
		Guest second = guest(client);
		UUID staleRoomId = UUID.randomUUID();
		jdbc.update("""
				INSERT INTO game_room (
					id, room_code, owner_player_id, status, map_id, map_revision,
					max_players, team_count, slots_per_team
				) VALUES (?, ?, ?, 'OPEN', 'map.warfire_crossroads', 1, 4, 2, 2)
				""", staleRoomId,
				"BAD" + staleRoomId.toString().substring(0, 8).toUpperCase(),
				owner.playerId());
		jdbc.update("""
				INSERT INTO game_room_member (room_id, player_id, team_no, seat_no, ready)
				VALUES (?, ?, 1, 1, TRUE)
				""", staleRoomId, owner.playerId());
		jdbc.update("""
				INSERT INTO game_room_member (room_id, player_id, team_no, seat_no, ready)
				VALUES (?, ?, 2, 1, TRUE)
				""", staleRoomId, second.playerId());

		assertThatThrownBy(() -> client.post()
				.uri("/api/v1/rooms/{roomId}/start", staleRoomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.retrieve()
				.toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Conflict.class)
				.satisfies(error -> assertThat(((HttpClientErrorException) error).getResponseBodyAsString())
						.contains("\"error\":\"MAP_SLOTS_UNSUPPORTED\""));
	}

	@Test
	void ownerLeavePromotesRemainingMemberAndEmptyRoomCloses() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		Guest owner = guest(client);
		Guest second = guest(client);
		UUID roomId = createRoom(client, owner.token());
		joinRoom(client, second.token(), roomId);

		client.post()
				.uri("/api/v1/rooms/{roomId}/leave", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(owner.token()))
				.retrieve()
				.toBodilessEntity();

		@SuppressWarnings("unchecked")
		Map<String, Object> room = client.get()
				.uri("/api/v1/rooms/{roomId}", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(second.token()))
				.retrieve()
				.body(Map.class);
		assertThat(room).containsEntry("ownerPlayerId", second.playerId().toString());
		assertThat((java.util.List<?>) room.get("members")).hasSize(1);

		client.post()
				.uri("/api/v1/rooms/{roomId}/leave", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(second.token()))
				.retrieve()
				.toBodilessEntity();
		@SuppressWarnings("unchecked")
		Map<String, Object> closed = client.get()
				.uri("/api/v1/rooms/{roomId}", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(second.token()))
				.retrieve()
				.body(Map.class);
		assertThat(closed).containsEntry("status", "CLOSED");
	}

	private Guest guest(RestClient client) {
		@SuppressWarnings("unchecked")
		Map<String, Object> login = client.post()
				.uri("/api/v1/auth/guest")
				.retrieve()
				.body(Map.class);
		return new Guest(UUID.fromString((String) login.get("playerId")), (String) login.get("accessToken"));
	}

	private UUID createRoom(RestClient client, String token) {
		@SuppressWarnings("unchecked")
		Map<String, Object> room = client.post()
				.uri("/api/v1/rooms")
				.header(HttpHeaders.AUTHORIZATION, bearer(token))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of("mapId", "map.warfire_crossroads", "mapRevision", 1, "slotsPerTeam", 1))
				.retrieve()
				.body(Map.class);
		return UUID.fromString((String) room.get("id"));
	}

	private void joinRoom(RestClient client, String token, UUID roomId) {
		client.post()
				.uri("/api/v1/rooms/{roomId}/join", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(token))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of())
				.retrieve()
				.toBodilessEntity();
	}

	private void ready(RestClient client, String token, UUID roomId) {
		client.post()
				.uri("/api/v1/rooms/{roomId}/ready", roomId)
				.header(HttpHeaders.AUTHORIZATION, bearer(token))
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of("ready", true))
				.retrieve()
				.toBodilessEntity();
	}

	private String bearer(String token) {
		return "Bearer " + token;
	}

	private record Guest(UUID playerId, String token) {
	}
}
