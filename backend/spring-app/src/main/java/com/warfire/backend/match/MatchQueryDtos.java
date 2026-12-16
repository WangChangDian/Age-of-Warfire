package com.warfire.backend.match;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public final class MatchQueryDtos {

	private MatchQueryDtos() {
	}

	public record MatchDetail(
			UUID matchId,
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
			MatchRoom room,
			MatchMap map,
			MatchResult result,
			List<MatchPlayer> players,
			MatchReplay replay) {
	}

	public record MatchRoom(
			UUID id,
			String roomCode,
			UUID ownerPlayerId,
			String status,
			int slotsPerTeam,
			int maxPlayers,
			Instant createdAt,
			Instant updatedAt) {
	}

	public record MatchMap(
			String mapId,
			int mapRevision,
			String title,
			String mapSha256,
			String mapLogicalHash,
			String mapPresentationHash,
			String mapRootHash) {
	}

	public record MatchResult(
			String outcome,
			Integer winnerTeamId,
			Instant settledAt) {
	}

	public record MatchPlayer(
			UUID playerId,
			String nickname,
			int teamNo,
			int seatNo,
			String role,
			String finalStatus,
			String outcome,
			String civilizationId,
			String civilizationPackVersion,
			String civilizationPackHash) {
	}

	public record MatchReplay(
			String status,
			ReplayMetadata metadata) {
	}

	public record ReplayMetadata(
			int formatVersion,
			String sha256,
			long sizeBytes,
			long durationMs,
			String status,
			boolean downloadAvailable) {
	}

	public record PlayerMatchSummary(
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
			String outcome,
			Integer winnerTeamId,
			String replayStatus) {
	}
}
