package com.warfire.backend.match;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class MatchResultRepository {

	private final JdbcTemplate jdbc;

	public MatchResultRepository(JdbcTemplate jdbc) {
		this.jdbc = jdbc;
	}

	public Optional<MatchResultRow> lockMatch(UUID matchId) {
		return jdbc.query("""
				SELECT id, room_id, status, winner_team
				FROM game_match
				WHERE id = ?
				FOR UPDATE
				""", (rs, rowNum) -> new MatchResultRow(
				rs.getObject("id", UUID.class),
				rs.getObject("room_id", UUID.class),
				rs.getString("status"),
				rs.getObject("winner_team", Integer.class)), matchId).stream().findFirst();
	}

	public List<MatchPlayerRow> findPlayers(UUID matchId) {
		return jdbc.query("""
				SELECT player_id, team_no
				FROM game_match_player
				WHERE match_id = ?
				ORDER BY team_no, seat_no, player_id
				""", (rs, rowNum) -> new MatchPlayerRow(
				rs.getObject("player_id", UUID.class),
				rs.getInt("team_no")), matchId);
	}

	public void updateMatchEnded(UUID matchId, Integer winnerTeamId) {
		jdbc.update("""
				UPDATE game_match
				SET status = 'ENDED', winner_team = ?, ended_at = now()
				WHERE id = ? AND status = 'RUNNING'
				""", winnerTeamId, matchId);
	}

	public void updatePlayerFinalStatus(UUID matchId, UUID playerId, String status) {
		jdbc.update("""
				UPDATE game_match_player
				SET final_status = ?
				WHERE match_id = ? AND player_id = ?
				""", status, matchId, playerId);
	}

	public void insertPlayerResult(UUID matchId, UUID playerId, int teamNo, boolean winner) {
		jdbc.update("""
				INSERT INTO game_match_result (match_id, player_id, team_no, is_winner)
				VALUES (?, ?, ?, ?)
				""", matchId, playerId, teamNo, winner);
	}

	public void insertReplayAsset(
			UUID replayId,
			UUID matchId,
			String objectKey,
			String sha256,
			long sizeBytes,
			long durationMs,
			int formatVersion) {
		jdbc.update("""
				INSERT INTO replay_asset (
					id, match_id, storage_provider, object_key, format_version, sha256,
					size_bytes, duration_ms, status, ready_at
				) VALUES (?, ?, 'SERVER_LOCAL', ?, ?, ?, ?, ?, 'READY', now())
				""", replayId, matchId, objectKey, formatVersion, sha256, sizeBytes, durationMs);
		jdbc.update("UPDATE game_match SET replay_status = 'READY' WHERE id = ?", matchId);
	}

	public void closeRoomForMatch(UUID roomId) {
		jdbc.update("UPDATE game_room SET status = 'CLOSED', updated_at = now() WHERE id = ?", roomId);
	}

	public record MatchResultRow(UUID id, UUID roomId, String status, Integer winnerTeamId) {
	}

	public record MatchPlayerRow(UUID playerId, int teamNo) {
	}
}
