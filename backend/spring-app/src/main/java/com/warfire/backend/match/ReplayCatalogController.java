package com.warfire.backend.match;

import java.util.UUID;

import org.springframework.http.HttpStatus;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/v1/matches")
public class ReplayCatalogController {

	private final ReplayCatalogRepository repository;

	public ReplayCatalogController(ReplayCatalogRepository repository) {
		this.repository = repository;
	}

	@GetMapping("/{matchId}/replay")
	public ReplayMetadata replay(Authentication authentication, @PathVariable UUID matchId) {
		UUID playerId = (UUID) authentication.getPrincipal();
		if (!repository.isMatchParticipant(matchId, playerId)) {
			throw new ResponseStatusException(HttpStatus.FORBIDDEN, "MATCH_PARTICIPANT_REQUIRED");
		}
		ReplayCatalogRepository.ReplayAssetRow asset = repository.findAsset(matchId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "REPLAY_NOT_READY"));
		return new ReplayMetadata(
				matchId,
				asset.formatVersion(),
				asset.sha256(),
				asset.sizeBytes(),
				asset.durationMs(),
				asset.status(),
				false);
	}

	public record ReplayMetadata(
			UUID matchId,
			int formatVersion,
			String sha256,
			long sizeBytes,
			long durationMs,
			String status,
			boolean downloadAvailable) {
	}
}
