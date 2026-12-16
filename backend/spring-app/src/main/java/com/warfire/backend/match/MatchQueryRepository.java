package com.warfire.backend.match;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class MatchQueryRepository {

	private final JdbcTemplate jdbc;

	public MatchQueryRepository(JdbcTemplate jdbc) {
		this.jdbc = jdbc;
	}

	public Optional<MatchRow> findMatch(UUID matchId) {
		return jdbc.query("""
				SELECT m.id, m.room_id, m.status, m.created_at, m.started_at, m.ended_at,
				       m.protocol_version, m.simulation_version, m.game_build,
				       m.ruleset_version, m.content_catalog_hash, m.tick_rate,
				       m.winner_team, m.replay_status,
				       m.map_id, m.map_revision, m.map_sha256, m.map_logical_hash,
				       m.map_presentation_hash, m.map_root_hash,
				       gm.title AS map_title
				FROM game_match m
				LEFT JOIN game_map gm ON gm.map_id = m.map_id AND gm.revision = m.map_revision
				WHERE m.id = ?
				""", this::mapMatch, matchId).stream().findFirst();
	}

	public Optional<Integer> findParticipantTeamNo(UUID matchId, UUID playerId) {
		return jdbc.query("""
				SELECT team_no
				FROM game_match_player
				WHERE match_id = ? AND player_id = ? AND role = 'PLAYER'
				""", (rs, rowNum) -> rs.getInt("team_no"), matchId, playerId).stream().findFirst();
	}

	public Optional<RoomRow> findRoom(UUID roomId) {
		return jdbc.query("""
				SELECT id, room_code, owner_player_id, status, slots_per_team, max_players,
				       created_at, updated_at
				FROM game_room
				WHERE id = ?
				""", this::mapRoom, roomId).stream().findFirst();
	}

	public List<PlayerRow> findPlayers(UUID matchId) {
		return jdbc.query("""
				SELECT p.player_id, profile.nickname, p.team_no, p.seat_no, p.role,
				       p.final_status, p.civilization_id, p.civilization_pack_version,
				       p.civilization_pack_hash
				FROM game_match_player p
				LEFT JOIN player_profile profile ON profile.player_id = p.player_id
				WHERE p.match_id = ? AND p.role = 'PLAYER'
				ORDER BY p.team_no, p.seat_no, p.player_id
				""", this::mapPlayer, matchId);
	}

	public Optional<ReplayAssetRow> findReplayAsset(UUID matchId) {
		return jdbc.query("""
				SELECT format_version, sha256, size_bytes, duration_ms, status
				FROM replay_asset
				WHERE match_id = ?
				""", (rs, rowNum) -> new ReplayAssetRow(
				rs.getInt("format_version"),
				rs.getString("sha256"),
				rs.getLong("size_bytes"),
				rs.getLong("duration_ms"),
				rs.getString("status")), matchId).stream().findFirst();
	}

	public List<PlayerMatchRow> findPlayerMatches(UUID playerId, int limit) {
		return jdbc.query("""
				SELECT m.id AS match_id, m.room_id, r.room_code, m.map_id, m.map_revision,
				       gm.title AS map_title, m.status, m.created_at, m.started_at, m.ended_at,
				       p.team_no, p.seat_no, m.winner_team, m.replay_status
				FROM game_match_player p
				JOIN game_match m ON m.id = p.match_id
				JOIN game_room r ON r.id = m.room_id
				LEFT JOIN game_map gm ON gm.map_id = m.map_id AND gm.revision = m.map_revision
				WHERE p.player_id = ? AND p.role = 'PLAYER'
				ORDER BY COALESCE(m.started_at, m.created_at) DESC, m.id DESC
				LIMIT ?
				""", this::mapPlayerMatch, playerId, limit);
	}

	private MatchRow mapMatch(ResultSet rs, int rowNum) throws SQLException {
		return new MatchRow(
				rs.getObject("id", UUID.class),
				rs.getObject("room_id", UUID.class),
				rs.getString("status"),
				instant(rs, "created_at"),
				instant(rs, "started_at"),
				instant(rs, "ended_at"),
				rs.getInt("protocol_version"),
				rs.getString("simulation_version"),
				rs.getString("game_build"),
				rs.getString("ruleset_version"),
				rs.getString("content_catalog_hash"),
				rs.getInt("tick_rate"),
				rs.getObject("winner_team", Integer.class),
				rs.getString("replay_status"),
				rs.getString("map_id"),
				rs.getInt("map_revision"),
				rs.getString("map_title"),
				rs.getString("map_sha256"),
				rs.getString("map_logical_hash"),
				rs.getString("map_presentation_hash"),
				rs.getString("map_root_hash"));
	}

	private RoomRow mapRoom(ResultSet rs, int rowNum) throws SQLException {
		return new RoomRow(
				rs.getObject("id", UUID.class),
				rs.getString("room_code"),
				rs.getObject("owner_player_id", UUID.class),
				rs.getString("status"),
				rs.getInt("slots_per_team"),
				rs.getInt("max_players"),
				instant(rs, "created_at"),
				instant(rs, "updated_at"));
	}

	private PlayerRow mapPlayer(ResultSet rs, int rowNum) throws SQLException {
		return new PlayerRow(
				rs.getObject("player_id", UUID.class),
				rs.getString("nickname"),
				rs.getInt("team_no"),
				rs.getInt("seat_no"),
				rs.getString("role"),
				rs.getString("final_status"),
				rs.getString("civilization_id"),
				rs.getString("civilization_pack_version"),
				rs.getString("civilization_pack_hash"));
	}

	private PlayerMatchRow mapPlayerMatch(ResultSet rs, int rowNum) throws SQLException {
		return new PlayerMatchRow(
				rs.getObject("match_id", UUID.class),
				rs.getObject("room_id", UUID.class),
				rs.getString("room_code"),
				rs.getString("map_id"),
				rs.getInt("map_revision"),
				rs.getString("map_title"),
				rs.getString("status"),
				instant(rs, "created_at"),
				instant(rs, "started_at"),
				instant(rs, "ended_at"),
				rs.getInt("team_no"),
				rs.getInt("seat_no"),
				rs.getObject("winner_team", Integer.class),
				rs.getString("replay_status"));
	}

	private static Instant instant(ResultSet rs, String column) throws SQLException {
		Timestamp value = rs.getTimestamp(column);
		return value == null ? null : value.toInstant();
	}

	public record MatchRow(
			UUID id,
			UUID roomId,
			String status,
			Instant createdAt,
			Instant startedAt,
			Instant endedAt,
			int protocolVersion,
			String simulationVersion,
			String gameBuild,
			String rulesetVersion,
			String contentCatalogHash,
			int tickRate,
			Integer winnerTeamId,
			String replayStatus,
			String mapId,
			int mapRevision,
			String mapTitle,
			String mapSha256,
			String mapLogicalHash,
			String mapPresentationHash,
			String mapRootHash) {
	}

	public record RoomRow(
			UUID id,
			String roomCode,
			UUID ownerPlayerId,
			String status,
			int slotsPerTeam,
			int maxPlayers,
			Instant createdAt,
			Instant updatedAt) {
	}

	public record PlayerRow(
			UUID playerId,
			String nickname,
			int teamNo,
			int seatNo,
			String role,
			String finalStatus,
			String civilizationId,
			String civilizationPackVersion,
			String civilizationPackHash) {
	}

	public record ReplayAssetRow(
			int formatVersion,
			String sha256,
			long sizeBytes,
			long durationMs,
			String status) {
	}

	public record PlayerMatchRow(
			UUID matchId,
			UUID roomId,
			String roomCode,
			String mapId,
			int mapRevision,
			String mapTitle,
			String status,
			Instant createdAt,
			Instant startedAt,
			Instant endedAt,
			int teamNo,
			int seatNo,
			Integer winnerTeamId,
			String replayStatus) {
	}
}
