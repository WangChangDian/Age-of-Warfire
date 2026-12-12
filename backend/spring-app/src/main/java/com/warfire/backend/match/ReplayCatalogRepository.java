package com.warfire.backend.match;

import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class ReplayCatalogRepository {

	private final JdbcTemplate jdbc;

	public ReplayCatalogRepository(JdbcTemplate jdbc) {
		this.jdbc = jdbc;
	}

	public boolean isMatchParticipant(UUID matchId, UUID playerId) {
		Integer count = jdbc.queryForObject("""
				SELECT count(*) FROM game_match_player WHERE match_id = ? AND player_id = ?
				""", Integer.class, matchId, playerId);
		return count != null && count > 0;
	}

	public Optional<ReplayAssetRow> findAsset(UUID matchId) {
		return jdbc.query("""
				SELECT match_id, format_version, sha256, size_bytes, duration_ms, status,
				       storage_provider
				FROM replay_asset
				WHERE match_id = ?
				""", (rs, rowNum) -> new ReplayAssetRow(
				rs.getObject("match_id", UUID.class),
				rs.getInt("format_version"),
				rs.getString("sha256"),
				rs.getLong("size_bytes"),
				rs.getLong("duration_ms"),
				rs.getString("status"),
				rs.getString("storage_provider")), matchId).stream().findFirst();
	}

	public record ReplayAssetRow(UUID matchId, int formatVersion, String sha256, long sizeBytes,
			long durationMs, String status, String storageProvider) {
	}
}
