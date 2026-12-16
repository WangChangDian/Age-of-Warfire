package com.warfire.backend.match;

import java.util.List;
import java.util.UUID;

import com.warfire.backend.match.MatchQueryDtos.MatchDetail;
import com.warfire.backend.match.MatchQueryDtos.PlayerMatchSummary;

import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class MatchQueryController {

	private final MatchQueryService service;

	public MatchQueryController(MatchQueryService service) {
		this.service = service;
	}

	@GetMapping("/matches/{matchId}")
	public MatchDetail getMatch(Authentication authentication, @PathVariable("matchId") UUID matchId) {
		return service.getMatch(matchId, playerId(authentication));
	}

	@GetMapping("/players/me/matches")
	public List<PlayerMatchSummary> listMyMatches(Authentication authentication,
			@RequestParam(name = "limit", required = false) Integer limit) {
		return service.listPlayerMatches(playerId(authentication), limit);
	}

	private UUID playerId(Authentication authentication) {
		return (UUID) authentication.getPrincipal();
	}
}
