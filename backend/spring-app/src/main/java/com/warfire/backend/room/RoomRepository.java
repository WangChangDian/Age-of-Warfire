package com.warfire.backend.room;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class RoomRepository {

	private final JdbcTemplate jdbc;

	public RoomRepository(JdbcTemplate jdbc) {
		this.jdbc = jdbc;
	}

	public Optional<GameMapRow> findActiveMap(String mapId, int revision) {
		return jdbc.query("""
				SELECT map_id, revision, title, sha256, logical_map_hash, presentation_hash,
				       map_root_hash, content_catalog_hash, max_slots_per_team
				FROM game_map
				WHERE map_id = ? AND revision = ? AND status = 'ACTIVE'
				""", this::mapGameMap, mapId, revision).stream().findFirst();
	}

	public void insertRoom(UUID roomId, String roomCode, UUID ownerPlayerId, String mapId, int mapRevision,
			int slotsPerTeam) {
		int maxPlayers = slotsPerTeam * 2;
		jdbc.update("""
				INSERT INTO game_room (
					id, room_code, owner_player_id, status, map_id, map_revision,
					max_players, team_count, slots_per_team
				) VALUES (?, ?, ?, 'OPEN', ?, ?, ?, 2, ?)
				""", roomId, roomCode, ownerPlayerId, mapId, mapRevision, maxPlayers, slotsPerTeam);
	}

	public void insertMember(UUID roomId, UUID playerId, int teamNo, int seatNo) {
		jdbc.update("""
				INSERT INTO game_room_member (room_id, player_id, team_no, seat_no)
				VALUES (?, ?, ?, ?)
				""", roomId, playerId, teamNo, seatNo);
	}

	public Optional<RoomRow> findRoom(UUID roomId) {
		return jdbc.query("""
				SELECT id, room_code, owner_player_id, status, map_id, map_revision,
				       max_players, team_count, slots_per_team, server_instance_id,
				       server_host, server_port, created_at, updated_at
				FROM game_room
				WHERE id = ?
				""", this::mapRoom, roomId).stream().findFirst();
	}

	public Optional<RoomRow> lockRoom(UUID roomId) {
		return jdbc.query("""
				SELECT id, room_code, owner_player_id, status, map_id, map_revision,
				       max_players, team_count, slots_per_team, server_instance_id,
				       server_host, server_port, created_at, updated_at
				FROM game_room
				WHERE id = ?
				FOR UPDATE
				""", this::mapRoom, roomId).stream().findFirst();
	}

	public List<RoomSummaryRow> listOpenRooms() {
		return jdbc.query("""
				SELECT r.id, r.room_code, r.owner_player_id, r.status, r.map_id, r.map_revision,
				       r.slots_per_team, r.max_players, r.created_at, count(m.player_id) AS member_count
				FROM game_room r
				LEFT JOIN game_room_member m ON m.room_id = r.id
				WHERE r.status = 'OPEN'
				GROUP BY r.id
				ORDER BY r.created_at DESC
				LIMIT 50
				""", this::mapRoomSummary);
	}

	public List<MemberRow> findMembers(UUID roomId) {
		return jdbc.query("""
				SELECT m.player_id, p.nickname, m.team_no, m.seat_no, m.ready, m.joined_at
				FROM game_room_member m
				JOIN player_profile p ON p.player_id = m.player_id
				WHERE m.room_id = ?
				ORDER BY m.team_no, m.seat_no
				""", this::mapMember, roomId);
	}

	public Optional<MemberRow> findMember(UUID roomId, UUID playerId) {
		return jdbc.query("""
				SELECT m.player_id, p.nickname, m.team_no, m.seat_no, m.ready, m.joined_at
				FROM game_room_member m
				JOIN player_profile p ON p.player_id = m.player_id
				WHERE m.room_id = ? AND m.player_id = ?
				""", this::mapMember, roomId, playerId).stream().findFirst();
	}

	public Optional<UUID> findActiveRoomId(UUID playerId) {
		return jdbc.query("""
				SELECT m.room_id
				FROM game_room_member m
				JOIN game_room r ON r.id = m.room_id
				WHERE m.player_id = ? AND r.status IN ('OPEN', 'STARTING', 'IN_MATCH')
				ORDER BY r.created_at DESC
				LIMIT 1
				""", (rs, rowNum) -> rs.getObject("room_id", UUID.class), playerId).stream().findFirst();
	}

	public int countTeam(UUID roomId, int teamNo) {
		Integer count = jdbc.queryForObject("""
				SELECT count(*) FROM game_room_member WHERE room_id = ? AND team_no = ?
				""", Integer.class, roomId, teamNo);
		return count == null ? 0 : count;
	}

	public boolean isSeatOccupied(UUID roomId, int teamNo, int seatNo) {
		Integer count = jdbc.queryForObject("""
				SELECT count(*) FROM game_room_member
				WHERE room_id = ? AND team_no = ? AND seat_no = ?
				""", Integer.class, roomId, teamNo, seatNo);
		return count != null && count > 0;
	}

	public int nextFreeSeat(UUID roomId, int teamNo, int slotsPerTeam) {
		for (int seat = 1; seat <= slotsPerTeam; seat++) {
			if (!isSeatOccupied(roomId, teamNo, seat)) {
				return seat;
			}
		}
		return 0;
	}

	public void setReady(UUID roomId, UUID playerId, boolean ready) {
		jdbc.update("""
				UPDATE game_room_member SET ready = ? WHERE room_id = ? AND player_id = ?
				""", ready, roomId, playerId);
		touchRoom(roomId);
	}

	public void deleteMember(UUID roomId, UUID playerId) {
		jdbc.update("DELETE FROM game_room_member WHERE room_id = ? AND player_id = ?", roomId, playerId);
	}

	public Optional<UUID> findNextOwnerCandidate(UUID roomId, UUID excludingPlayerId) {
		return jdbc.query("""
				SELECT player_id FROM game_room_member
				WHERE room_id = ? AND player_id <> ?
				ORDER BY joined_at, player_id
				LIMIT 1
				""", (rs, rowNum) -> rs.getObject("player_id", UUID.class), roomId, excludingPlayerId)
				.stream().findFirst();
	}

	public void updateOwner(UUID roomId, UUID ownerPlayerId) {
		jdbc.update("UPDATE game_room SET owner_player_id = ?, updated_at = now() WHERE id = ?", ownerPlayerId, roomId);
	}

	public void updateRoomStatus(UUID roomId, String status) {
		jdbc.update("UPDATE game_room SET status = ?, updated_at = now() WHERE id = ?", status, roomId);
	}

	public void updateRoomStarted(UUID roomId, String serverInstanceId, String serverHost, int serverPort) {
		jdbc.update("""
				UPDATE game_room
				SET status = 'IN_MATCH', server_instance_id = ?, server_host = ?, server_port = ?,
				    updated_at = now()
				WHERE id = ?
				""", serverInstanceId, serverHost, serverPort, roomId);
	}

	public void insertMatch(UUID matchId, UUID roomId, String contentCatalogHash, GameMapRow map,
			String simulationVersion, String gameBuild, String rulesetVersion, long rngSeed, int tickRate) {
		jdbc.update("""
				INSERT INTO game_match (
					id, room_id, status, protocol_version, simulation_version, game_build,
					ruleset_version, content_catalog_hash, map_id, map_revision, map_sha256,
					map_logical_hash, map_presentation_hash, map_root_hash, rng_seed, tick_rate, started_at
				) VALUES (?, ?, 'RUNNING', 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, now())
				""", matchId, roomId, simulationVersion, gameBuild, rulesetVersion, contentCatalogHash,
				map.mapId(), map.revision(), map.sha256(), map.logicalMapHash(), map.presentationHash(),
				map.mapRootHash(), rngSeed, tickRate);
	}

	public void insertMatchPlayer(UUID matchId, MemberRow member, String contentCatalogHash) {
		jdbc.update("""
				INSERT INTO game_match_player (
					match_id, player_id, team_no, seat_no, role, final_status,
					civilization_id, civilization_pack_version, civilization_pack_hash, joined_at
				) VALUES (?, ?, ?, ?, 'PLAYER', 'ACTIVE', 'civ.warfire', '0.1.0', ?, now())
				""", matchId, member.playerId(), member.teamNo(), member.seatNo(), contentCatalogHash);
	}

	public Optional<MatchRow> findCurrentMatch(UUID roomId) {
		return jdbc.query("""
				SELECT id, room_id, status, protocol_version, content_catalog_hash
				FROM game_match
				WHERE room_id = ?
				ORDER BY created_at DESC
				LIMIT 1
				""", this::mapMatch, roomId).stream().findFirst();
	}

	private void touchRoom(UUID roomId) {
		jdbc.update("UPDATE game_room SET updated_at = now() WHERE id = ?", roomId);
	}

	private GameMapRow mapGameMap(ResultSet rs, int rowNum) throws SQLException {
		return new GameMapRow(
				rs.getString("map_id"),
				rs.getInt("revision"),
				rs.getString("title"),
				rs.getString("sha256"),
				rs.getString("logical_map_hash"),
				rs.getString("presentation_hash"),
				rs.getString("map_root_hash"),
				rs.getString("content_catalog_hash"),
				rs.getInt("max_slots_per_team"));
	}

	private RoomRow mapRoom(ResultSet rs, int rowNum) throws SQLException {
		return new RoomRow(
				rs.getObject("id", UUID.class),
				rs.getString("room_code"),
				rs.getObject("owner_player_id", UUID.class),
				rs.getString("status"),
				rs.getString("map_id"),
				rs.getInt("map_revision"),
				rs.getInt("max_players"),
				rs.getInt("team_count"),
				rs.getInt("slots_per_team"),
				rs.getString("server_instance_id"),
				rs.getString("server_host"),
				rs.getObject("server_port", Integer.class),
				rs.getTimestamp("created_at").toInstant(),
				rs.getTimestamp("updated_at").toInstant());
	}

	private RoomSummaryRow mapRoomSummary(ResultSet rs, int rowNum) throws SQLException {
		return new RoomSummaryRow(
				rs.getObject("id", UUID.class),
				rs.getString("room_code"),
				rs.getObject("owner_player_id", UUID.class),
				rs.getString("status"),
				rs.getString("map_id"),
				rs.getInt("map_revision"),
				rs.getInt("slots_per_team"),
				rs.getInt("max_players"),
				rs.getInt("member_count"),
				rs.getTimestamp("created_at").toInstant());
	}

	private MemberRow mapMember(ResultSet rs, int rowNum) throws SQLException {
		return new MemberRow(
				rs.getObject("player_id", UUID.class),
				rs.getString("nickname"),
				rs.getInt("team_no"),
				rs.getInt("seat_no"),
				rs.getBoolean("ready"),
				rs.getTimestamp("joined_at").toInstant());
	}

	private MatchRow mapMatch(ResultSet rs, int rowNum) throws SQLException {
		return new MatchRow(
				rs.getObject("id", UUID.class),
				rs.getObject("room_id", UUID.class),
				rs.getString("status"),
				rs.getInt("protocol_version"),
				rs.getString("content_catalog_hash"));
	}

	public record GameMapRow(String mapId, int revision, String title, String sha256, String logicalMapHash,
			String presentationHash, String mapRootHash, String contentCatalogHash, int maxSlotsPerTeam) {
	}

	public record RoomRow(UUID id, String roomCode, UUID ownerPlayerId, String status, String mapId, int mapRevision,
			int maxPlayers, int teamCount, int slotsPerTeam, String serverInstanceId, String serverHost,
			Integer serverPort, Instant createdAt, Instant updatedAt) {
	}

	public record RoomSummaryRow(UUID id, String roomCode, UUID ownerPlayerId, String status, String mapId,
			int mapRevision, int slotsPerTeam, int maxPlayers, int memberCount, Instant createdAt) {
	}

	public record MemberRow(UUID playerId, String nickname, int teamNo, int seatNo, boolean ready,
			Instant joinedAt) {
	}

	public record MatchRow(UUID id, UUID roomId, String status, int protocolVersion, String contentCatalogHash) {
	}
}
