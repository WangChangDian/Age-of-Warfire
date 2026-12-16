package com.warfire.backend.match;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.sql.Types;
import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

import com.warfire.backend.auth.AuthTokenStore;
import com.warfire.backend.auth.TestAuthConfiguration;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.SqlParameterValue;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("test")
@Import(TestAuthConfiguration.class)
class MatchQueryIntegrationTests {

	private static final String DEFAULT_MAP_ID = "map.warfire_crossroads";
	private static final int DEFAULT_MAP_REVISION = 1;
	private static final String CONTENT_CATALOG_HASH = "sha256:" + "1".repeat(64);
	private static final String CIVILIZATION_PACK_HASH = "sha256:" + "2".repeat(64);
	private static final String SERVER_INSTANCE_SECRET = "secret-instance-id";
	private static final String SERVER_HOST_SECRET = "secret-host.internal";
	private static final int SERVER_PORT_SECRET = 59999;
	private static final String STORAGE_PROVIDER_SECRET = "SECRET_PROVIDER";
	private static final String OBJECT_KEY_SECRET = "secret/replay/object.rpl";
	private static final long RNG_SEED_SECRET = 987654321012345L;
	private static final Instant BASE_TIME = Instant.parse("2026-12-16T07:00:00Z");

	private static final Snapshot DEFAULT_SNAPSHOT = new Snapshot(
			DEFAULT_MAP_ID,
			DEFAULT_MAP_REVISION,
			"3".repeat(64),
			"4".repeat(64),
			"5".repeat(64),
			"6".repeat(64),
			"v1.4-p1",
			CONTENT_CATALOG_HASH);

	@LocalServerPort
	int port;

	@Autowired
	JdbcTemplate jdbc;

	@Autowired
	AuthTokenStore tokenStore;

	@Autowired
	ObjectMapper objectMapper;

	private RestClient client;

	@BeforeEach
	void setUp() {
		client = RestClient.create("http://127.0.0.1:" + port);
	}

	@Test
	void participantReadsRunningMatchWithoutResultOrReplayMetadata() throws Exception {
		Instant createdAt = Instant.parse("2026-12-16T10:00:00Z");
		Instant startedAt = Instant.parse("2026-12-16T10:01:00Z");
		Instant roomCreatedAt = Instant.parse("2026-12-16T09:58:00Z");
		Instant roomUpdatedAt = Instant.parse("2026-12-16T09:59:30Z");
		Player viewer = createPlayer(uniqueNickname("Alice"));
		Player teammate = createPlayer(uniqueNickname("Bob"));
		Player opponentWithoutProfile = createPlayer(null);
		Player spectator = createPlayer(uniqueNickname("Spectator"));
		String mapId = "map.query.legacy." + UUID.randomUUID().toString().substring(0, 8);
		Snapshot mapCatalogSnapshot = new Snapshot(
				mapId, 2, "9".repeat(64), "8".repeat(64), "7".repeat(64), "6".repeat(64),
				"old-rules", "sha256:" + "5".repeat(64));
		insertMap(mapId, 2, "旧版战场", "DEPRECATED", mapCatalogSnapshot);
		Snapshot lockedSnapshot = new Snapshot(
				mapId, 2, "a".repeat(64), "b".repeat(64), "c".repeat(64), "d".repeat(64),
				"v1.4-p1", CONTENT_CATALOG_HASH);
		RoomFixture room = insertRoom(viewer.id(), mapId, 2, "IN_MATCH", roomCreatedAt, roomUpdatedAt);
		UUID matchId = insertMatch(
				room.id(), "RUNNING", createdAt, startedAt, null, null, "PENDING", lockedSnapshot);
		insertMatchPlayer(matchId, opponentWithoutProfile.id(), 2, 1, "PLAYER", "ACTIVE");
		insertMatchPlayer(matchId, viewer.id(), 1, 2, "PLAYER", "ACTIVE");
		insertMatchPlayer(matchId, teammate.id(), 1, 1, "PLAYER", "ACTIVE");
		insertMatchPlayer(matchId, spectator.id(), 2, 2, "SPECTATOR", "ACTIVE");
		insertMatchResult(matchId, viewer.id(), 1);

		String raw = getRaw("/api/v1/matches/" + matchId, viewer.token());
		assertNoInternalFields(raw);
		Map<String, Object> detail = readMap(raw);

		assertThat(detail).containsOnlyKeys(
				"matchId", "status", "createdAt", "startedAt", "endedAt", "protocolVersion",
				"simulationVersion", "gameBuild", "rulesetVersion", "contentCatalogHash", "tickRate",
				"room", "map", "result", "players", "replay");
		assertThat(detail.get("matchId")).isEqualTo(matchId.toString());
		assertThat(detail.get("status")).isEqualTo("RUNNING");
		assertThat(detail.get("createdAt")).isEqualTo(createdAt.toString());
		assertThat(detail.get("startedAt")).isEqualTo(startedAt.toString());
		assertThat(detail.get("endedAt")).isNull();
		assertThat(detail.get("protocolVersion")).isEqualTo(1);
		assertThat(detail.get("simulationVersion")).isEqualTo("0.1.3");
		assertThat(detail.get("gameBuild")).isEqualTo("test-build");
		assertThat(detail.get("rulesetVersion")).isEqualTo("v1.4-p1");
		assertThat(detail.get("contentCatalogHash")).isEqualTo(CONTENT_CATALOG_HASH);
		assertThat(detail.get("tickRate")).isEqualTo(20);
		assertThat(detail.get("result")).isNull();

		Map<String, Object> roomJson = asMap(detail.get("room"));
		assertThat(roomJson).containsOnlyKeys(
				"id", "roomCode", "ownerPlayerId", "status", "slotsPerTeam", "maxPlayers",
				"createdAt", "updatedAt");
		assertThat(roomJson.get("id")).isEqualTo(room.id().toString());
		assertThat(roomJson.get("roomCode")).isEqualTo(room.code());
		assertThat(roomJson.get("ownerPlayerId")).isEqualTo(viewer.id().toString());
		assertThat(roomJson.get("status")).isEqualTo("IN_MATCH");
		assertThat(roomJson.get("slotsPerTeam")).isEqualTo(2);
		assertThat(roomJson.get("maxPlayers")).isEqualTo(4);
		assertThat(roomJson.get("createdAt")).isEqualTo(roomCreatedAt.toString());
		assertThat(roomJson.get("updatedAt")).isEqualTo(roomUpdatedAt.toString());

		Map<String, Object> mapJson = asMap(detail.get("map"));
		assertThat(mapJson).containsOnlyKeys(
				"mapId", "mapRevision", "title", "mapSha256", "mapLogicalHash",
				"mapPresentationHash", "mapRootHash");
		assertThat(mapJson.get("mapId")).isEqualTo(mapId);
		assertThat(mapJson.get("mapRevision")).isEqualTo(2);
		assertThat(mapJson.get("title")).isEqualTo("旧版战场");
		assertThat(mapJson.get("mapSha256")).isEqualTo("a".repeat(64));
		assertThat(mapJson.get("mapLogicalHash")).isEqualTo("b".repeat(64));
		assertThat(mapJson.get("mapPresentationHash")).isEqualTo("c".repeat(64));
		assertThat(mapJson.get("mapRootHash")).isEqualTo("d".repeat(64));

		List<Map<String, Object>> players = asList(detail.get("players"));
		assertThat(players).hasSize(3);
		assertThat(players).extracting(player -> player.get("playerId")).containsExactly(
				teammate.id().toString(),
				viewer.id().toString(),
				opponentWithoutProfile.id().toString());
		for (Map<String, Object> player : players) {
			assertPlayerKeys(player);
			assertThat(((Number) player.get("teamNo")).intValue()).isBetween(1, 2);
			assertThat(((Number) player.get("seatNo")).intValue()).isBetween(1, 4);
			assertThat(player.get("role")).isEqualTo("PLAYER");
			assertThat(player.get("finalStatus")).isEqualTo("ACTIVE");
			assertThat(player.get("outcome")).isNull();
			assertThat(player.get("civilizationId")).isEqualTo("civ.warfire");
			assertThat(player.get("civilizationPackVersion")).isEqualTo("0.1.0");
			assertThat(player.get("civilizationPackHash")).isEqualTo(CIVILIZATION_PACK_HASH);
		}
		assertThat(players.get(0).get("nickname")).isEqualTo(teammate.nickname());
		assertThat(players.get(1).get("nickname")).isEqualTo(viewer.nickname());
		assertThat(players.get(2).get("nickname")).isNull();

		Map<String, Object> replay = asMap(detail.get("replay"));
		assertThat(replay).containsOnlyKeys("status", "metadata");
		assertThat(replay.get("status")).isEqualTo("PENDING");
		assertThat(replay.get("metadata")).isNull();
	}

	@Test
	void endedMatchReturnsOutcomesFromViewerAndPlayerPerspectives() throws Exception {
		Player winner = createPlayer(uniqueNickname("Winner"));
		Player loser = createPlayer(uniqueNickname("Loser"));
		Instant createdAt = Instant.parse("2026-12-16T10:00:00Z");
		Instant startedAt = Instant.parse("2026-12-16T10:01:00Z");
		Instant endedAt = Instant.parse("2026-12-16T10:21:00Z");
		RoomFixture room = insertRoom(
				winner.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				createdAt.minusSeconds(60), endedAt);
		UUID matchId = insertMatch(room.id(), "ENDED", createdAt, startedAt, endedAt, 1, "PENDING");
		insertMatchPlayer(matchId, winner.id(), 1, 1, "PLAYER", "WINNER");
		insertMatchPlayer(matchId, loser.id(), 2, 1, "PLAYER", "DEFEATED");

		Map<String, Object> winnerDetail = readMap(getRaw("/api/v1/matches/" + matchId, winner.token()));
		Map<String, Object> winnerResult = asMap(winnerDetail.get("result"));
		assertThat(winnerResult).containsOnlyKeys("outcome", "winnerTeamId", "settledAt");
		assertThat(winnerResult.get("outcome")).isEqualTo("WIN");
		assertThat(winnerResult.get("winnerTeamId")).isEqualTo(1);
		assertThat(winnerResult.get("settledAt")).isEqualTo(endedAt.toString());
		List<Map<String, Object>> winnerViewPlayers = asList(winnerDetail.get("players"));
		assertThat(findPlayer(winnerViewPlayers, winner.id()).get("outcome")).isEqualTo("WIN");
		assertThat(findPlayer(winnerViewPlayers, loser.id()).get("outcome")).isEqualTo("LOSS");

		Map<String, Object> loserDetail = readMap(getRaw("/api/v1/matches/" + matchId, loser.token()));
		Map<String, Object> loserResult = asMap(loserDetail.get("result"));
		assertThat(loserResult.get("outcome")).isEqualTo("LOSS");
		assertThat(loserResult.get("winnerTeamId")).isEqualTo(1);
		assertThat(loserResult.get("settledAt")).isEqualTo(endedAt.toString());
		List<Map<String, Object>> loserViewPlayers = asList(loserDetail.get("players"));
		assertThat(findPlayer(loserViewPlayers, winner.id()).get("outcome")).isEqualTo("WIN");
		assertThat(findPlayer(loserViewPlayers, loser.id()).get("outcome")).isEqualTo("LOSS");
	}

	@Test
	void endedDrawKeepsDefeatedStatusesButReportsDrawOutcome() throws Exception {
		Player first = createPlayer(uniqueNickname("DrawOne"));
		Player second = createPlayer(uniqueNickname("DrawTwo"));
		Instant createdAt = Instant.parse("2026-12-16T11:00:00Z");
		Instant startedAt = Instant.parse("2026-12-16T11:01:00Z");
		Instant endedAt = Instant.parse("2026-12-16T11:31:00Z");
		RoomFixture room = insertRoom(
				first.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				createdAt.minusSeconds(60), endedAt);
		UUID matchId = insertMatch(room.id(), "ENDED", createdAt, startedAt, endedAt, null, "PENDING");
		insertMatchPlayer(matchId, first.id(), 1, 1, "PLAYER", "DEFEATED");
		insertMatchPlayer(matchId, second.id(), 2, 1, "PLAYER", "DEFEATED");

		for (Player viewer : List.of(first, second)) {
			Map<String, Object> detail = readMap(getRaw("/api/v1/matches/" + matchId, viewer.token()));
			Map<String, Object> result = asMap(detail.get("result"));
			assertThat(result.get("outcome")).isEqualTo("DRAW");
			assertThat(result.get("winnerTeamId")).isNull();
			assertThat(result.get("settledAt")).isEqualTo(endedAt.toString());
			List<Map<String, Object>> players = asList(detail.get("players"));
			assertThat(players).hasSize(2);
			for (Map<String, Object> player : players) {
				assertThat(player.get("finalStatus")).isEqualTo("DEFEATED");
				assertThat(player.get("outcome")).isEqualTo("DRAW");
			}
		}
	}

	@Test
	void readyReplayReturnsSafeMetadataWithDownloadDisabled() throws Exception {
		Player viewer = createPlayer(uniqueNickname("ReplayViewer"));
		Player opponent = createPlayer(uniqueNickname("ReplayOpponent"));
		Instant createdAt = Instant.parse("2026-12-16T12:00:00Z");
		Instant endedAt = Instant.parse("2026-12-16T12:20:00Z");
		RoomFixture room = insertRoom(
				viewer.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				createdAt.minusSeconds(60), endedAt);
		UUID matchId = insertMatch(room.id(), "ENDED", createdAt, createdAt, endedAt, 1, "READY");
		insertMatchPlayer(matchId, viewer.id(), 1, 1, "PLAYER", "WINNER");
		insertMatchPlayer(matchId, opponent.id(), 2, 1, "PLAYER", "DEFEATED");
		String replaySha256 = "e".repeat(64);
		insertReplayAsset(matchId, "READY", 3, replaySha256, 3_000_000_000L, 4_000_000_000L);

		String raw = getRaw("/api/v1/matches/" + matchId, viewer.token());
		assertNoInternalFields(raw);
		Map<String, Object> detail = readMap(raw);
		Map<String, Object> replay = asMap(detail.get("replay"));
		assertThat(replay).containsOnlyKeys("status", "metadata");
		assertThat(replay.get("status")).isEqualTo("READY");
		Map<String, Object> metadata = asMap(replay.get("metadata"));
		assertThat(metadata).containsOnlyKeys(
				"formatVersion", "sha256", "sizeBytes", "durationMs", "status", "downloadAvailable");
		assertThat(metadata.get("formatVersion")).isEqualTo(3);
		assertThat(metadata.get("sha256")).isEqualTo(replaySha256);
		assertThat(((Number) metadata.get("sizeBytes")).longValue()).isEqualTo(3_000_000_000L);
		assertThat(((Number) metadata.get("durationMs")).longValue()).isEqualTo(4_000_000_000L);
		assertThat(metadata.get("status")).isEqualTo("READY");
		assertThat(metadata.get("downloadAvailable")).isEqualTo(false);
	}

	@Test
	void legacySnapshotWithMissingVersionsAndHashesIsReadable() throws Exception {
		Player viewer = createPlayer(uniqueNickname("Legacy"));
		Instant createdAt = Instant.parse("2026-12-16T13:00:00Z");
		RoomFixture room = insertRoom(
				viewer.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "IN_MATCH",
				createdAt.minusSeconds(60), createdAt);
		UUID matchId = insertMatch(room.id(), "RUNNING", createdAt, null, null, null, "PENDING");
		insertMatchPlayer(matchId, viewer.id(), 1, 1, "PLAYER", "ACTIVE");
		String missingMapId = "map.query.missing." + UUID.randomUUID().toString().substring(0, 8);
		jdbc.update("""
				UPDATE game_match
				SET map_id = ?, map_revision = 7, map_logical_hash = NULL,
				    map_presentation_hash = NULL, map_root_hash = NULL,
				    ruleset_version = NULL, content_catalog_hash = NULL,
				    started_at = NULL, ended_at = NULL
				WHERE id = ?
				""", missingMapId, matchId);

		Map<String, Object> detail = readMap(getRaw("/api/v1/matches/" + matchId, viewer.token()));
		assertThat(detail.get("status")).isEqualTo("RUNNING");
		assertThat(detail.get("startedAt")).isNull();
		assertThat(detail.get("endedAt")).isNull();
		assertThat(detail.get("rulesetVersion")).isNull();
		assertThat(detail.get("contentCatalogHash")).isNull();
		assertThat(detail.get("result")).isNull();
		Map<String, Object> map = asMap(detail.get("map"));
		assertThat(map.get("mapId")).isEqualTo(missingMapId);
		assertThat(map.get("mapRevision")).isEqualTo(7);
		assertThat(map.get("title")).isNull();
		assertThat(map.get("mapSha256")).isEqualTo(DEFAULT_SNAPSHOT.mapSha256());
		assertThat(map.get("mapLogicalHash")).isNull();
		assertThat(map.get("mapPresentationHash")).isNull();
		assertThat(map.get("mapRootHash")).isNull();
	}

	@Test
	void errorsFollowAuthenticationExistenceAndPlayerParticipationOrder() {
		Player member = createPlayer(uniqueNickname("Member"));
		Player outsider = createPlayer(uniqueNickname("Outsider"));
		Player spectator = createPlayer(uniqueNickname("SpectatorRole"));
		Instant createdAt = Instant.parse("2026-12-16T14:00:00Z");
		RoomFixture room = insertRoom(
				member.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "IN_MATCH",
				createdAt.minusSeconds(60), createdAt);
		UUID matchId = insertMatch(room.id(), "RUNNING", createdAt, createdAt, null, null, "PENDING");
		insertMatchPlayer(matchId, member.id(), 1, 1, "PLAYER", "ACTIVE");
		insertMatchPlayer(matchId, spectator.id(), 2, 1, "SPECTATOR", "ACTIVE");

		assertError("/api/v1/matches/" + UUID.randomUUID(), member.token(), 404, "MATCH_NOT_FOUND");
		assertError("/api/v1/matches/" + matchId, outsider.token(), 403, "MATCH_PARTICIPANT_REQUIRED");
		assertError("/api/v1/matches/" + matchId, spectator.token(), 403, "MATCH_PARTICIPANT_REQUIRED");
		assertError("/api/v1/matches/not-a-uuid", member.token(), 400, "BAD_REQUEST");
		assertError("/api/v1/matches/" + matchId, null, 401, "UNAUTHORIZED");
		assertError("/api/v1/players/me/matches", null, 401, "UNAUTHORIZED");
	}

	@Test
	void listReturnsOnlyCurrentPlayersMatchesInStableOrder() throws Exception {
		Player player = createPlayer(uniqueNickname("ListOwner"));
		Player other = createPlayer(uniqueNickname("ListOther"));
		Player emptyPlayer = createPlayer(uniqueNickname("Empty"));
		Instant tieTime = BASE_TIME;

		RoomFixture firstRoom = insertRoom(
				player.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				Instant.parse("2025-12-31T23:59:00Z"), tieTime.plusSeconds(14400));
		UUID firstMatch = insertMatch(
				firstRoom.id(), "ENDED", Instant.parse("2026-01-01T00:00:00Z"),
				tieTime.plusSeconds(10800), tieTime.plusSeconds(12000), 1, "READY");
		insertMatchPlayer(firstMatch, player.id(), 1, 2, "PLAYER", "WINNER");

		RoomFixture secondRoom = insertRoom(
				player.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "IN_MATCH",
				tieTime.minusSeconds(60), tieTime.plusSeconds(7200));
		UUID secondMatch = insertMatch(
				secondRoom.id(), "RUNNING", tieTime.plusSeconds(7200),
				null, null, null, "PENDING");
		insertMatchPlayer(secondMatch, player.id(), 2, 1, "PLAYER", "ACTIVE");

		RoomFixture thirdRoom = insertRoom(
				player.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				tieTime.minusSeconds(60), tieTime.plusSeconds(57600));
		UUID thirdMatch = insertMatch(
				thirdRoom.id(), "ENDED", tieTime.plusSeconds(57600),
				tieTime.plusSeconds(3600), tieTime.plusSeconds(7200), null, "NOT_REQUIRED");
		insertMatchPlayer(thirdMatch, player.id(), 2, 1, "PLAYER", "DEFEATED");

		UUID lowTieMatch = UUID.fromString("00000000-0000-0000-0000-000000000001");
		RoomFixture lowTieRoom = insertRoom(
				player.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				tieTime.minusSeconds(60), tieTime.plusSeconds(60));
		insertMatch(lowTieMatch, lowTieRoom.id(), "ENDED", tieTime, tieTime, tieTime.plusSeconds(60),
				2, "PENDING", DEFAULT_SNAPSHOT);
		insertMatchPlayer(lowTieMatch, player.id(), 1, 1, "PLAYER", "DEFEATED");

		UUID highTieMatch = UUID.fromString("00000000-0000-0000-0000-000000000002");
		RoomFixture highTieRoom = insertRoom(
				player.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "IN_MATCH",
				tieTime.minusSeconds(60), tieTime.plusSeconds(60));
		insertMatch(highTieMatch, highTieRoom.id(), "RUNNING", tieTime, tieTime, null,
				null, "PENDING", DEFAULT_SNAPSHOT);
		insertMatchPlayer(highTieMatch, player.id(), 2, 1, "PLAYER", "ACTIVE");

		RoomFixture otherRoom = insertRoom(
				other.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "CLOSED",
				tieTime.plusSeconds(72000), tieTime.plusSeconds(72000));
		UUID otherMatch = insertMatch(
				otherRoom.id(), "ENDED", tieTime.plusSeconds(72000),
				tieTime.plusSeconds(72000), tieTime.plusSeconds(73000), 2, "PENDING");
		insertMatchPlayer(otherMatch, other.id(), 2, 1, "PLAYER", "WINNER");

		RoomFixture spectatorRoom = insertRoom(
				other.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "IN_MATCH",
				tieTime.plusSeconds(73000), tieTime.plusSeconds(73000));
		UUID spectatorMatch = insertMatch(
				spectatorRoom.id(), "RUNNING", tieTime.plusSeconds(73000),
				tieTime.plusSeconds(73000), null, null, "PENDING");
		insertMatchPlayer(spectatorMatch, player.id(), 1, 1, "SPECTATOR", "ACTIVE");
		insertMatchPlayer(spectatorMatch, other.id(), 2, 1, "PLAYER", "ACTIVE");

		String raw = getRaw("/api/v1/players/me/matches?playerId=" + other.id(), player.token());
		assertNoInternalFields(raw);
		List<Map<String, Object>> matches = readList(raw);
		assertThat(matches).extracting(match -> match.get("matchId")).containsExactly(
				firstMatch.toString(),
				secondMatch.toString(),
				thirdMatch.toString(),
				highTieMatch.toString(),
				lowTieMatch.toString());
		for (Map<String, Object> match : matches) {
			assertSummaryKeys(match);
		}

		Map<String, Object> first = matches.get(0);
		assertThat(first.get("roomId")).isEqualTo(firstRoom.id().toString());
		assertThat(first.get("roomCode")).isEqualTo(firstRoom.code());
		assertThat(first.get("mapId")).isEqualTo(DEFAULT_MAP_ID);
		assertThat(first.get("mapRevision")).isEqualTo(DEFAULT_MAP_REVISION);
		assertThat(first.get("mapTitle")).isEqualTo("烽火十字路");
		assertThat(first.get("status")).isEqualTo("ENDED");
		assertThat(first.get("createdAt")).isEqualTo("2026-01-01T00:00:00Z");
		assertThat(first.get("startedAt")).isEqualTo(tieTime.plusSeconds(10800).toString());
		assertThat(first.get("endedAt")).isEqualTo(tieTime.plusSeconds(12000).toString());
		assertThat(first.get("teamNo")).isEqualTo(1);
		assertThat(first.get("seatNo")).isEqualTo(2);
		assertThat(first.get("outcome")).isEqualTo("WIN");
		assertThat(first.get("winnerTeamId")).isEqualTo(1);
		assertThat(first.get("replayStatus")).isEqualTo("READY");

		Map<String, Object> running = matches.get(1);
		assertThat(running.get("outcome")).isNull();
		assertThat(running.get("winnerTeamId")).isNull();
		assertThat(running.get("startedAt")).isNull();
		assertThat(running.get("createdAt")).isEqualTo(tieTime.plusSeconds(7200).toString());

		Map<String, Object> draw = matches.get(2);
		assertThat(draw.get("status")).isEqualTo("ENDED");
		assertThat(draw.get("outcome")).isEqualTo("DRAW");
		assertThat(draw.get("winnerTeamId")).isNull();
		assertThat(draw.get("replayStatus")).isEqualTo("NOT_REQUIRED");

		assertThat(matches.get(3).get("outcome")).isNull();
		assertThat(matches.get(4).get("outcome")).isEqualTo("LOSS");

		assertThat(getRaw("/api/v1/players/me/matches", emptyPlayer.token())).isEqualTo("[]");
	}

	@Test
	void listAppliesDefaultLimitAndValidatesBounds() throws Exception {
		Player player = createPlayer(uniqueNickname("History"));
		List<UUID> matchIds = new ArrayList<>();
		for (int i = 0; i < 21; i++) {
			Instant createdAt = BASE_TIME.plusSeconds(i * 60L);
			RoomFixture room = insertRoom(
					player.id(), DEFAULT_MAP_ID, DEFAULT_MAP_REVISION, "IN_MATCH",
					createdAt.minusSeconds(30), createdAt);
			UUID matchId = insertMatch(room.id(), "RUNNING", createdAt, null, null, null, "PENDING");
			insertMatchPlayer(matchId, player.id(), 1, 1, "PLAYER", "ACTIVE");
			matchIds.add(matchId);
		}

		List<Map<String, Object>> defaultList = readList(
				getRaw("/api/v1/players/me/matches", player.token()));
		assertThat(defaultList).hasSize(20);
		assertThat(defaultList.get(0).get("matchId")).isEqualTo(matchIds.get(20).toString());
		assertThat(defaultList.get(19).get("matchId")).isEqualTo(matchIds.get(1).toString());

		List<Map<String, Object>> single = readList(
				getRaw("/api/v1/players/me/matches?limit=1", player.token()));
		assertThat(single).hasSize(1);
		assertThat(single.get(0).get("matchId")).isEqualTo(matchIds.get(20).toString());

		List<Map<String, Object>> maximum = readList(
				getRaw("/api/v1/players/me/matches?limit=100", player.token()));
		assertThat(maximum).hasSize(21);
		assertThat(maximum.get(0).get("matchId")).isEqualTo(matchIds.get(20).toString());
		assertThat(maximum.get(20).get("matchId")).isEqualTo(matchIds.get(0).toString());

		for (String invalid : List.of("0", "101", "-1")) {
			assertError("/api/v1/players/me/matches?limit=" + invalid, player.token(), 400, "LIMIT_INVALID");
		}
		for (String malformed : List.of("abc", "1.5")) {
			assertError("/api/v1/players/me/matches?limit=" + malformed, player.token(), 400, "BAD_REQUEST");
		}
	}

	private Player createPlayer(String nickname) {
		UUID playerId = UUID.randomUUID();
		jdbc.update("""
				INSERT INTO player_account (id, login_provider, provider_subject)
				VALUES (?, 'GUEST', ?)
				""", playerId, "guest:match-query:" + playerId);
		if (nickname != null) {
			jdbc.update("""
					INSERT INTO player_profile (player_id, nickname)
					VALUES (?, ?)
					""", playerId, nickname);
		}
		String token = tokenStore.issue(playerId, Duration.ofHours(1));
		return new Player(playerId, nickname, token);
	}

	private void insertMap(String mapId, int revision, String title, String status, Snapshot snapshot) {
		jdbc.update("""
				INSERT INTO game_map (
					map_id, revision, title, manifest, sha256, logical_map_hash,
					presentation_hash, map_root_hash, content_catalog_hash,
					max_slots_per_team, status
				) VALUES (?, ?, ?, '{}', ?, ?, ?, ?, ?, 4, ?)
				""", mapId, revision, title, snapshot.mapSha256(), snapshot.mapLogicalHash(),
				snapshot.mapPresentationHash(), snapshot.mapRootHash(), CONTENT_CATALOG_HASH, status);
	}

	private RoomFixture insertRoom(UUID ownerPlayerId, String mapId, int mapRevision, String status,
			Instant createdAt, Instant updatedAt) {
		UUID roomId = UUID.randomUUID();
		String roomCode = "Q" + roomId.toString().replace("-", "").substring(0, 12).toUpperCase(Locale.ROOT);
		jdbc.update("""
				INSERT INTO game_room (
					id, room_code, owner_player_id, status, map_id, map_revision,
					max_players, team_count, slots_per_team, server_instance_id,
					server_host, server_port, created_at, updated_at
				) VALUES (?, ?, ?, ?, ?, ?, 4, 2, 2, ?, ?, ?, ?, ?)
				""", roomId, roomCode, ownerPlayerId, status, mapId, mapRevision,
				SERVER_INSTANCE_SECRET, SERVER_HOST_SECRET, SERVER_PORT_SECRET,
				timestamp(createdAt), timestamp(updatedAt));
		return new RoomFixture(roomId, roomCode);
	}

	private UUID insertMatch(UUID roomId, String status, Instant createdAt, Instant startedAt,
			Instant endedAt, Integer winnerTeamId, String replayStatus) {
		return insertMatch(roomId, status, createdAt, startedAt, endedAt, winnerTeamId, replayStatus,
				DEFAULT_SNAPSHOT);
	}

	private UUID insertMatch(UUID roomId, String status, Instant createdAt, Instant startedAt,
			Instant endedAt, Integer winnerTeamId, String replayStatus, Snapshot snapshot) {
		UUID matchId = UUID.randomUUID();
		insertMatch(matchId, roomId, status, createdAt, startedAt, endedAt, winnerTeamId, replayStatus, snapshot);
		return matchId;
	}

	private void insertMatch(UUID matchId, UUID roomId, String status, Instant createdAt,
			Instant startedAt, Instant endedAt, Integer winnerTeamId, String replayStatus,
			Snapshot snapshot) {
		jdbc.update("""
				INSERT INTO game_match (
					id, room_id, status, protocol_version, simulation_version, game_build,
					ruleset_version, content_catalog_hash, map_id, map_revision, map_sha256,
					map_logical_hash, map_presentation_hash, map_root_hash, rng_seed,
					tick_rate, winner_team, started_at, ended_at, replay_status, created_at
				) VALUES (?, ?, ?, 1, '0.1.3', 'test-build', ?, ?, ?, ?, ?, ?, ?, ?, ?,
				20, ?, ?, ?, ?, ?)
				""", matchId, roomId, status, snapshot.rulesetVersion(), snapshot.contentCatalogHash(),
				snapshot.mapId(), snapshot.mapRevision(), snapshot.mapSha256(),
				snapshot.mapLogicalHash(), snapshot.mapPresentationHash(), snapshot.mapRootHash(),
				RNG_SEED_SECRET, winnerTeamId, timestamp(startedAt), timestamp(endedAt),
				replayStatus, timestamp(createdAt));
	}

	private void insertMatchPlayer(UUID matchId, UUID playerId, int teamNo, int seatNo,
			String role, String finalStatus) {
		jdbc.update("""
				INSERT INTO game_match_player (
					match_id, player_id, team_no, seat_no, role, final_status,
					civilization_id, civilization_pack_version, civilization_pack_hash, joined_at
				) VALUES (?, ?, ?, ?, ?, ?, 'civ.warfire', '0.1.0', ?, ?)
				""", matchId, playerId, teamNo, seatNo, role, finalStatus,
				CIVILIZATION_PACK_HASH, timestamp(BASE_TIME));
	}

	private void insertMatchResult(UUID matchId, UUID playerId, int teamNo) {
		jdbc.update("""
				INSERT INTO game_match_result (match_id, player_id, team_no, is_winner)
				VALUES (?, ?, ?, FALSE)
				""", matchId, playerId, teamNo);
	}

	private void insertReplayAsset(UUID matchId, String status, int formatVersion,
			String sha256, long sizeBytes, long durationMs) {
		jdbc.update("""
				INSERT INTO replay_asset (
					id, match_id, storage_provider, object_key, format_version, sha256,
					size_bytes, duration_ms, status, ready_at
				) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
				""", UUID.randomUUID(), matchId, STORAGE_PROVIDER_SECRET, OBJECT_KEY_SECRET,
				formatVersion, sha256, sizeBytes, durationMs, status, timestamp(BASE_TIME));
	}

	private String getRaw(String path, String token) {
		return client.get()
				.uri(path)
				.header(HttpHeaders.AUTHORIZATION, bearer(token))
				.retrieve()
				.body(String.class);
	}

	private void assertError(String path, String token, int expectedStatus, String expectedCode) {
		assertThatThrownBy(() -> {
			var request = client.get().uri(path);
			if (token != null) {
				request.header(HttpHeaders.AUTHORIZATION, bearer(token));
			}
			request.retrieve().toBodilessEntity();
		}).isInstanceOfSatisfying(HttpClientErrorException.class, error -> {
			assertThat(error.getStatusCode().value()).isEqualTo(expectedStatus);
			assertThat(error.getResponseBodyAsString()).contains("\"error\":\"" + expectedCode + "\"");
		});
	}

	private Map<String, Object> readMap(String raw) throws Exception {
		@SuppressWarnings("unchecked")
		Map<String, Object> parsed = objectMapper.readValue(raw, Map.class);
		return parsed;
	}

	private List<Map<String, Object>> readList(String raw) throws Exception {
		@SuppressWarnings("unchecked")
		List<Map<String, Object>> parsed = objectMapper.readValue(raw, List.class);
		return parsed;
	}

	@SuppressWarnings("unchecked")
	private static Map<String, Object> asMap(Object value) {
		return (Map<String, Object>) value;
	}

	@SuppressWarnings("unchecked")
	private static List<Map<String, Object>> asList(Object value) {
		return (List<Map<String, Object>>) value;
	}

	private static Map<String, Object> findPlayer(List<Map<String, Object>> players, UUID playerId) {
		return players.stream()
				.filter(player -> playerId.toString().equals(player.get("playerId")))
				.findFirst()
				.orElseThrow();
	}

	private static void assertNoInternalFields(String raw) {
		assertThat(raw).doesNotContain(
				"rngSeed", "rng_seed", "serverInstanceId", "serverHost", "server_host",
				"serverPort", "server_port", "objectKey", "object_key", "storageProvider",
				"storage_provider", "statsJson", "stats_json", SERVER_INSTANCE_SECRET,
				SERVER_HOST_SECRET, STORAGE_PROVIDER_SECRET, OBJECT_KEY_SECRET);
	}

	private static void assertPlayerKeys(Map<String, Object> player) {
		assertThat(player).containsOnlyKeys(
				"playerId", "nickname", "teamNo", "seatNo", "role", "finalStatus", "outcome",
				"civilizationId", "civilizationPackVersion", "civilizationPackHash");
	}

	private static void assertSummaryKeys(Map<String, Object> match) {
		assertThat(match).containsOnlyKeys(
				"matchId", "roomId", "roomCode", "mapId", "mapRevision", "mapTitle", "status",
				"createdAt", "startedAt", "endedAt", "teamNo", "seatNo", "outcome",
				"winnerTeamId", "replayStatus");
	}

	private static SqlParameterValue timestamp(Instant instant) {
		return new SqlParameterValue(
				Types.TIMESTAMP_WITH_TIMEZONE,
				instant == null ? null : OffsetDateTime.ofInstant(instant, ZoneOffset.UTC));
	}

	private static String uniqueNickname(String prefix) {
		return prefix + "-" + UUID.randomUUID().toString().substring(0, 8);
	}

	private static String bearer(String token) {
		return "Bearer " + token;
	}

	private record Player(UUID id, String nickname, String token) {
	}

	private record RoomFixture(UUID id, String code) {
	}

	private record Snapshot(
			String mapId,
			int mapRevision,
			String mapSha256,
			String mapLogicalHash,
			String mapPresentationHash,
			String mapRootHash,
			String rulesetVersion,
			String contentCatalogHash) {
	}
}
