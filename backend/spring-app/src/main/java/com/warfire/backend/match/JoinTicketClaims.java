package com.warfire.backend.match;

import java.util.UUID;

public record JoinTicketClaims(
		int protocolVersion,
		String matchId,
		UUID playerId,
		int teamId,
		String role,
		long expiresAtEpochSeconds,
		String nonce,
		String contentCatalogHash) {
}
