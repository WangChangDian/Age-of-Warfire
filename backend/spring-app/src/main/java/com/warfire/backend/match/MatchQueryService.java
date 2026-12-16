package com.warfire.backend.match;

import java.util.List;
import java.util.UUID;

import com.warfire.backend.match.MatchQueryDtos.MatchDetail;
import com.warfire.backend.match.MatchQueryDtos.MatchMap;
import com.warfire.backend.match.MatchQueryDtos.MatchPlayer;
import com.warfire.backend.match.MatchQueryDtos.MatchReplay;
import com.warfire.backend.match.MatchQueryDtos.MatchResult;
import com.warfire.backend.match.MatchQueryDtos.MatchRoom;
import com.warfire.backend.match.MatchQueryDtos.PlayerMatchSummary;
import com.warfire.backend.match.MatchQueryDtos.ReplayMetadata;
import com.warfire.backend.match.MatchQueryRepository.MatchRow;
import com.warfire.backend.match.MatchQueryRepository.RoomRow;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class MatchQueryService {

	private static final int DEFAULT_LIMIT = 20;
	private static final int MIN_LIMIT = 1;
	private static final int MAX_LIMIT = 100;

	private final MatchQueryRepository repository;

	public MatchQueryService(MatchQueryRepository repository) {
		this.repository = repository;
	}

	@Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
	public MatchDetail getMatch(UUID matchId, UUID viewerPlayerId) {
		MatchRow match = repository.findMatch(matchId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "MATCH_NOT_FOUND"));
		int viewerTeamNo = repository.findParticipantTeamNo(matchId, viewerPlayerId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.FORBIDDEN, "MATCH_PARTICIPANT_REQUIRED"));
		RoomRow room = repository.findRoom(match.roomId())
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "MATCH_ROOM_MISSING"));

		List<MatchPlayer> players = repository.findPlayers(matchId).stream()
				.map(player -> new MatchPlayer(
						player.playerId(),
						player.nickname(),
						player.teamNo(),
						player.seatNo(),
						player.role(),
						player.finalStatus(),
						outcome(match.status(), match.winnerTeamId(), player.teamNo()),
						player.civilizationId(),
						player.civilizationPackVersion(),
						player.civilizationPackHash()))
				.toList();
		ReplayMetadata replayMetadata = repository.findReplayAsset(matchId)
				.map(asset -> new ReplayMetadata(
						asset.formatVersion(),
						asset.sha256(),
						asset.sizeBytes(),
						asset.durationMs(),
						asset.status(),
						false))
				.orElse(null);
		MatchResult result = "ENDED".equals(match.status())
				? new MatchResult(
						outcome(match.status(), match.winnerTeamId(), viewerTeamNo),
						match.winnerTeamId(),
						match.endedAt())
				: null;

		return new MatchDetail(
				match.id(),
				match.status(),
				match.createdAt(),
				match.startedAt(),
				match.endedAt(),
				match.protocolVersion(),
				match.simulationVersion(),
				match.gameBuild(),
				match.rulesetVersion(),
				match.contentCatalogHash(),
				match.tickRate(),
				new MatchRoom(
						room.id(),
						room.roomCode(),
						room.ownerPlayerId(),
						room.status(),
						room.slotsPerTeam(),
						room.maxPlayers(),
						room.createdAt(),
						room.updatedAt()),
				new MatchMap(
						match.mapId(),
						match.mapRevision(),
						match.mapTitle(),
						match.mapSha256(),
						match.mapLogicalHash(),
						match.mapPresentationHash(),
						match.mapRootHash()),
				result,
				players,
				new MatchReplay(match.replayStatus(), replayMetadata));
	}

	@Transactional(readOnly = true)
	public List<PlayerMatchSummary> listPlayerMatches(UUID playerId, Integer requestedLimit) {
		int limit = requestedLimit == null ? DEFAULT_LIMIT : requestedLimit;
		if (limit < MIN_LIMIT || limit > MAX_LIMIT) {
			throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "LIMIT_INVALID");
		}
		return repository.findPlayerMatches(playerId, limit).stream()
				.map(row -> new PlayerMatchSummary(
						row.matchId(),
						row.roomId(),
						row.roomCode(),
						row.mapId(),
						row.mapRevision(),
						row.mapTitle(),
						row.status(),
						row.createdAt(),
						row.startedAt(),
						row.endedAt(),
						row.teamNo(),
						row.seatNo(),
						outcome(row.status(), row.winnerTeamId(), row.teamNo()),
						row.winnerTeamId(),
						row.replayStatus()))
				.toList();
	}

	private static String outcome(String matchStatus, Integer winnerTeamId, int teamNo) {
		if (!"ENDED".equals(matchStatus)) {
			return null;
		}
		if (winnerTeamId == null) {
			return "DRAW";
		}
		return winnerTeamId == teamNo ? "WIN" : "LOSS";
	}
}
