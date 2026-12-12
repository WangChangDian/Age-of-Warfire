package com.warfire.backend.match;

import java.util.UUID;

import com.warfire.backend.match.MatchResultRepository.MatchPlayerRow;
import com.warfire.backend.match.MatchResultRepository.MatchResultRow;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class MatchResultService {

	private final MatchResultRepository repository;

	public MatchResultService(MatchResultRepository repository) {
		this.repository = repository;
	}

	@Transactional
	public MatchResultResponse record(UUID matchId, Integer winnerTeamId, int tick, String stateHash) {
		if (winnerTeamId != null && winnerTeamId != 1 && winnerTeamId != 2) {
			throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "WINNER_TEAM_INVALID");
		}
		if (tick < 0 || stateHash == null || !stateHash.startsWith("sha256:")) {
			throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "MATCH_STATE_INVALID");
		}
		MatchResultRow match = repository.lockMatch(matchId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "MATCH_NOT_FOUND"));
		if ("ENDED".equals(match.status())) {
			if (match.winnerTeamId() == null ? winnerTeamId == null : match.winnerTeamId().equals(winnerTeamId)) {
				return new MatchResultResponse(matchId, "ENDED", winnerTeamId, tick);
			}
			throw new ResponseStatusException(HttpStatus.CONFLICT, "MATCH_ALREADY_SETTLED");
		}
		if (!"RUNNING".equals(match.status())) {
			throw new ResponseStatusException(HttpStatus.CONFLICT, "MATCH_NOT_RUNNING");
		}
		repository.updateMatchEnded(matchId, winnerTeamId);
		for (MatchPlayerRow player : repository.findPlayers(matchId)) {
			boolean winner = winnerTeamId != null && player.teamNo() == winnerTeamId;
			repository.updatePlayerFinalStatus(matchId, player.playerId(), winner ? "WINNER" : "DEFEATED");
			repository.insertPlayerResult(matchId, player.playerId(), player.teamNo(), winner);
		}
		repository.closeRoomForMatch(match.roomId());
		return new MatchResultResponse(matchId, "ENDED", winnerTeamId, tick);
	}

	public record MatchResultResponse(UUID matchId, String status, Integer winnerTeamId, int tick) {
	}
}
