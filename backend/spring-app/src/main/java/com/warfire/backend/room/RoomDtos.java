package com.warfire.backend.room;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

public final class RoomDtos {

	private RoomDtos() {
	}

	public record CreateRoomRequest(
			@NotBlank String mapId,
			@NotNull @Min(1) Integer mapRevision,
			@NotNull @Min(1) @Max(4) Integer slotsPerTeam) {
	}

	public record JoinRoomRequest(Integer teamNo) {
	}

	public record ReadyRequest(boolean ready) {
	}

	public record MemberResponse(
			UUID playerId,
			String nickname,
			int teamNo,
			int seatNo,
			boolean ready,
			boolean owner) {
	}

	public record RoomResponse(
			UUID id,
			String roomCode,
			UUID ownerPlayerId,
			String status,
			String mapId,
			int mapRevision,
			int slotsPerTeam,
			int maxPlayers,
			List<MemberResponse> members,
			Instant createdAt,
			Instant updatedAt) {
	}

	public record RoomSummaryResponse(
			UUID id,
			String roomCode,
			UUID ownerPlayerId,
			String status,
			String mapId,
			int mapRevision,
			int slotsPerTeam,
			int maxPlayers,
			int memberCount,
			Instant createdAt) {
	}

	public record StartMatchResponse(
			UUID roomId,
			UUID matchId,
			String matchStatus,
			String serverHost,
			int serverPort,
			int protocolVersion,
			String contentCatalogHash,
			String joinTicket,
			String mapId,
			int mapRevision,
			long rngSeed) {
	}

	public record JoinTicketResponse(
			UUID roomId,
			UUID matchId,
			String serverHost,
			int serverPort,
			int protocolVersion,
			String contentCatalogHash,
			String joinTicket) {
	}

	public record SpectatorTicketResponse(
			UUID roomId,
			UUID matchId,
			String serverHost,
			int serverPort,
			int protocolVersion,
			String contentCatalogHash,
			String joinTicket,
			String role) {
	}
}
