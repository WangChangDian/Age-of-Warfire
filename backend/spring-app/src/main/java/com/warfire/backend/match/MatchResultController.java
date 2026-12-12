package com.warfire.backend.match;

import java.util.UUID;

import jakarta.validation.Valid;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/internal/v1/matches")
public class MatchResultController {

	private final MatchResultService service;
	private final String internalToken;

	public MatchResultController(MatchResultService service,
			@Value("${warfire.internal.result-token}") String internalToken) {
		this.service = service;
		this.internalToken = internalToken;
	}

	@PostMapping("/{matchId}/result")
	@ResponseStatus(HttpStatus.OK)
	public MatchResultService.MatchResultResponse report(
			@PathVariable UUID matchId,
			@RequestHeader("X-Warfire-Internal-Token") String token,
			@Valid @RequestBody MatchResultRequest request) {
		if (!internalToken.equals(token)) {
			throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "INTERNAL_TOKEN_INVALID");
		}
		return service.record(
				matchId,
				request.winnerTeamId(),
				request.tick(),
				request.stateHash(),
				request.replayPath(),
				request.replaySha256(),
				request.replaySizeBytes(),
				request.replayDurationMs(),
				request.replayFormatVersion());
	}

	public record MatchResultRequest(
			@com.fasterxml.jackson.annotation.JsonProperty("winner_team_id") Integer winnerTeamId,
			int tick,
			@com.fasterxml.jackson.annotation.JsonProperty("state_hash") String stateHash,
			@com.fasterxml.jackson.annotation.JsonProperty("replay_path") String replayPath,
			@com.fasterxml.jackson.annotation.JsonProperty("replay_sha256") String replaySha256,
			@com.fasterxml.jackson.annotation.JsonProperty("replay_size_bytes") Long replaySizeBytes,
			@com.fasterxml.jackson.annotation.JsonProperty("replay_duration_ms") Long replayDurationMs,
			@com.fasterxml.jackson.annotation.JsonProperty("replay_format_version") Integer replayFormatVersion) {
	}
}
