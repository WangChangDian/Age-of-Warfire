package com.warfire.backend.room;

import java.security.SecureRandom;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

import com.warfire.backend.match.JoinTicketService;
import com.warfire.backend.room.RoomDtos.CreateRoomRequest;
import com.warfire.backend.room.RoomDtos.JoinTicketResponse;
import com.warfire.backend.room.RoomDtos.MemberResponse;
import com.warfire.backend.room.RoomDtos.RoomResponse;
import com.warfire.backend.room.RoomDtos.RoomSummaryResponse;
import com.warfire.backend.room.RoomDtos.SpectatorTicketResponse;
import com.warfire.backend.room.RoomDtos.StartMatchResponse;
import com.warfire.backend.room.RoomRepository.GameMapRow;
import com.warfire.backend.room.RoomRepository.MatchRow;
import com.warfire.backend.room.RoomRepository.MemberRow;
import com.warfire.backend.room.RoomRepository.RoomRow;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class RoomService {

	private static final Pattern CATALOG_HASH = Pattern.compile("^sha256:[0-9a-f]{64}$");
	private static final SecureRandom RANDOM = new SecureRandom();

	private final RoomRepository repository;
	private final JoinTicketService joinTicketService;
	private final GameServerAllocator gameServerAllocator;
	private final String contentCatalogHash;
	private final String simulationVersion;
	private final String gameBuild;
	private final String rulesetVersion;
	private final int tickRate;
	private final String resultCallbackBaseUrl;
	private final String internalResultToken;

	public RoomService(
			RoomRepository repository,
			JoinTicketService joinTicketService,
			GameServerAllocator gameServerAllocator,
			@Value("${warfire.content.catalog-hash:}") String contentCatalogHash,
			@Value("${warfire.match.simulation-version:0.1.3}") String simulationVersion,
			@Value("${warfire.match.game-build:0.1.0-dev}") String gameBuild,
			@Value("${warfire.match.ruleset-version:v1.4-p1}") String rulesetVersion,
			@Value("${warfire.match.tick-rate:20}") int tickRate,
			@Value("${warfire.game-server.result-callback-base-url:}") String resultCallbackBaseUrl,
			@Value("${warfire.internal.result-token:}") String internalResultToken) {
		this.repository = repository;
		this.joinTicketService = joinTicketService;
		this.gameServerAllocator = gameServerAllocator;
		this.contentCatalogHash = contentCatalogHash;
		this.simulationVersion = simulationVersion;
		this.gameBuild = gameBuild;
		this.rulesetVersion = rulesetVersion;
		this.tickRate = tickRate;
		this.resultCallbackBaseUrl = resultCallbackBaseUrl == null ? "" : resultCallbackBaseUrl;
		this.internalResultToken = internalResultToken == null ? "" : internalResultToken;
	}

	@Transactional
	public RoomResponse create(UUID ownerPlayerId, CreateRoomRequest request) {
		ensureContentCatalogConfigured();
		if (repository.findActiveRoomId(ownerPlayerId).isPresent()) {
			throw conflict("ALREADY_IN_ROOM");
		}
		GameMapRow map = repository.findActiveMap(request.mapId(), request.mapRevision())
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "MAP_NOT_FOUND"));
		if (!contentCatalogHash.equals(map.contentCatalogHash())) {
			throw conflict("MAP_CATALOG_MISMATCH");
		}
		if (request.slotsPerTeam() > map.maxSlotsPerTeam()) {
			throw conflict("MAP_SLOTS_UNSUPPORTED");
		}
		UUID roomId = UUID.randomUUID();
		String roomCode = newRoomCode();
		repository.insertRoom(roomId, roomCode, ownerPlayerId, request.mapId(), request.mapRevision(),
				request.slotsPerTeam());
		repository.insertMember(roomId, ownerPlayerId, 1, 1);
		return getRequiredRoom(roomId);
	}

	@Transactional(readOnly = true)
	public List<RoomSummaryResponse> listOpen() {
		return repository.listOpenRooms().stream()
				.map(row -> new RoomSummaryResponse(row.id(), row.roomCode(), row.ownerPlayerId(), row.status(),
						row.mapId(), row.mapRevision(), row.slotsPerTeam(), row.maxPlayers(), row.memberCount(),
						row.createdAt()))
				.toList();
	}

	@Transactional(readOnly = true)
	public RoomResponse get(UUID roomId) {
		return getRequiredRoom(roomId);
	}

	@Transactional
	public RoomResponse join(UUID roomId, UUID playerId, Integer requestedTeamNo) {
		RoomRow room = lockRequiredRoom(roomId);
		if (!room.status().equals("OPEN")) {
			throw conflict("ROOM_NOT_OPEN");
		}
		RoomRepository.MemberRow existing = repository.findMember(roomId, playerId).orElse(null);
		if (existing != null) {
			return getRequiredRoom(roomId);
		}
		repository.findActiveRoomId(playerId).ifPresent(activeRoomId -> {
			throw conflict("ALREADY_IN_ROOM");
		});
		int teamNo = chooseTeam(room, requestedTeamNo);
		if (repository.countTeam(roomId, teamNo) >= room.slotsPerTeam()) {
			throw conflict("TEAM_FULL");
		}
		int seatNo = repository.nextFreeSeat(roomId, teamNo, room.slotsPerTeam());
		if (seatNo == 0) {
			throw conflict("ROOM_FULL");
		}
		repository.insertMember(roomId, playerId, teamNo, seatNo);
		return getRequiredRoom(roomId);
	}

	@Transactional
	public void leave(UUID roomId, UUID playerId) {
		RoomRow room = lockRequiredRoom(roomId);
		RoomRepository.MemberRow member = repository.findMember(roomId, playerId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "ROOM_MEMBER_NOT_FOUND"));
		if (!room.status().equals("OPEN")) {
			throw conflict("ROOM_NOT_OPEN");
		}
		repository.deleteMember(roomId, playerId);
		if (room.ownerPlayerId().equals(playerId)) {
			repository.findNextOwnerCandidate(roomId, playerId)
					.ifPresentOrElse(
							nextOwner -> repository.updateOwner(roomId, nextOwner),
							() -> repository.updateRoomStatus(roomId, "CLOSED"));
		}
	}

	@Transactional
	public RoomResponse setReady(UUID roomId, UUID playerId, boolean ready) {
		RoomRow room = lockRequiredRoom(roomId);
		if (!room.status().equals("OPEN")) {
			throw conflict("ROOM_NOT_OPEN");
		}
		if (repository.findMember(roomId, playerId).isEmpty()) {
			throw new ResponseStatusException(HttpStatus.NOT_FOUND, "ROOM_MEMBER_NOT_FOUND");
		}
		repository.setReady(roomId, playerId, ready);
		return getRequiredRoom(roomId);
	}

	@Transactional
	public StartMatchResponse start(UUID roomId, UUID playerId) {
		ensureContentCatalogConfigured();
		RoomRow room = lockRequiredRoom(roomId);
		if (!room.ownerPlayerId().equals(playerId)) {
			throw new ResponseStatusException(HttpStatus.FORBIDDEN, "ROOM_OWNER_REQUIRED");
		}
		if (!room.status().equals("OPEN")) {
			throw conflict("ROOM_NOT_OPEN");
		}
		List<MemberRow> members = repository.findMembers(roomId);
		long teamOne = members.stream().filter(member -> member.teamNo() == 1).count();
		long teamTwo = members.stream().filter(member -> member.teamNo() == 2).count();
		if (teamOne == 0 || teamOne != teamTwo) {
			throw conflict("TEAMS_NOT_BALANCED");
		}
		if (members.stream().anyMatch(member -> !member.ready())) {
			throw conflict("MEMBERS_NOT_READY");
		}
		GameMapRow map = repository.findActiveMap(room.mapId(), room.mapRevision())
				.orElseThrow(() -> conflict("MAP_NOT_AVAILABLE"));
		if (!contentCatalogHash.equals(map.contentCatalogHash())) {
			throw conflict("MAP_CATALOG_MISMATCH");
		}
		if (room.slotsPerTeam() > map.maxSlotsPerTeam()) {
			throw conflict("MAP_SLOTS_UNSUPPORTED");
		}
		MemberRow requester = members.stream()
				.filter(member -> member.playerId().equals(playerId))
				.findFirst()
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "ROOM_MEMBER_NOT_FOUND"));

		UUID matchId = UUID.randomUUID();
		long rngSeed = RANDOM.nextLong(1, Long.MAX_VALUE);
		repository.insertMatch(matchId, roomId, contentCatalogHash, map, simulationVersion, gameBuild,
				rulesetVersion, rngSeed, tickRate);
		for (MemberRow member : members) {
			repository.insertMatchPlayer(matchId, member, contentCatalogHash);
		}
		var sortedMembers = members.stream()
				.sorted((left, right) -> {
					int teamCompare = Integer.compare(left.teamNo(), right.teamNo());
					return teamCompare != 0 ? teamCompare : Integer.compare(left.seatNo(), right.seatNo());
				})
				.toList();
		var playerSpecs = new java.util.ArrayList<GameServerAllocator.PlayerSpec>();
		for (int index = 0; index < sortedMembers.size(); index++) {
			MemberRow member = sortedMembers.get(index);
			playerSpecs.add(new GameServerAllocator.PlayerSpec(
					member.playerId().toString(),
					index + 1,
					member.teamNo(),
					member.seatNo(),
					"civ.warfire",
					"spawn.warfire.team" + member.teamNo() + ".slot" + member.seatNo(),
					"HUMAN"));
		}
		String callbackBase = resultCallbackBaseUrl.replaceAll("/+$", "");
		String resultCallbackUrl = callbackBase.isEmpty() ? "" : callbackBase + "/internal/v1/matches/" + matchId + "/result";
		GameServerAllocator.Allocation allocation = gameServerAllocator.allocate(
				new GameServerAllocator.AllocationRequest(
						matchId.toString(), room.mapId(), room.mapRevision(), rngSeed, contentCatalogHash,
						1, tickRate, playerSpecs, resultCallbackUrl, internalResultToken));
		try {
			repository.updateRoomStarted(roomId, allocation.instanceId(), allocation.host(), allocation.port());
			String ticket = joinTicketService.issue(matchId.toString(), playerId, requester.teamNo(), "PLAYER",
					contentCatalogHash);
			return new StartMatchResponse(roomId, matchId, "RUNNING", allocation.host(), allocation.port(), 1,
					contentCatalogHash, ticket, room.mapId(), room.mapRevision(), rngSeed);
		} catch (RuntimeException ex) {
			gameServerAllocator.release(allocation.instanceId());
			throw ex;
		}
	}

	@Transactional(readOnly = true)
	public JoinTicketResponse issueJoinTicket(UUID roomId, UUID playerId) {
		ensureContentCatalogConfigured();
		RoomRow room = getRoomRow(roomId);
		if (!room.status().equals("IN_MATCH")) {
			throw conflict("ROOM_NOT_IN_MATCH");
		}
		RoomRepository.MemberRow member = repository.findMember(roomId, playerId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "ROOM_MEMBER_NOT_FOUND"));
		MatchRow match = repository.findCurrentMatch(roomId)
				.orElseThrow(() -> conflict("MATCH_NOT_FOUND"));
		if (room.serverHost() == null || room.serverHost().isBlank()
				|| room.serverPort() == null || room.serverPort() < 1) {
			throw conflict("MATCH_SERVER_NOT_READY");
		}
		String ticket = joinTicketService.issue(match.id().toString(), playerId, member.teamNo(), "PLAYER",
				match.contentCatalogHash());
		return new JoinTicketResponse(roomId, match.id(), room.serverHost(), room.serverPort(),
				match.protocolVersion(), match.contentCatalogHash(), ticket);
	}

	@Transactional(readOnly = true)
	public SpectatorTicketResponse issueSpectatorTicket(UUID roomId, UUID spectatorPlayerId) {
		ensureContentCatalogConfigured();
		RoomRow room = getRoomRow(roomId);
		if (!room.status().equals("IN_MATCH")) {
			throw conflict("ROOM_NOT_IN_MATCH");
		}
		MatchRow match = repository.findCurrentMatch(roomId)
				.orElseThrow(() -> conflict("MATCH_NOT_FOUND"));
		if (room.serverHost() == null || room.serverHost().isBlank()
				|| room.serverPort() == null || room.serverPort() < 1) {
			throw conflict("MATCH_SERVER_NOT_READY");
		}
		String ticket = joinTicketService.issue(match.id().toString(), spectatorPlayerId, 1, "SPECTATOR",
				match.contentCatalogHash());
		return new SpectatorTicketResponse(roomId, match.id(), room.serverHost(), room.serverPort(),
				match.protocolVersion(), match.contentCatalogHash(), ticket, "SPECTATOR");
	}

	private RoomRow getRoomRow(UUID roomId) {
		return repository.findRoom(roomId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "ROOM_NOT_FOUND"));
	}

	private RoomRow lockRequiredRoom(UUID roomId) {
		return repository.lockRoom(roomId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "ROOM_NOT_FOUND"));
	}

	private RoomResponse getRequiredRoom(UUID roomId) {
		RoomRow room = getRoomRow(roomId);
		List<MemberResponse> members = repository.findMembers(roomId).stream()
				.map(member -> new MemberResponse(member.playerId(), member.nickname(), member.teamNo(),
						member.seatNo(), member.ready(), member.playerId().equals(room.ownerPlayerId())))
				.toList();
		return new RoomResponse(room.id(), room.roomCode(), room.ownerPlayerId(), room.status(), room.mapId(),
				room.mapRevision(), room.slotsPerTeam(), room.maxPlayers(), members, room.createdAt(),
				room.updatedAt());
	}

	private int chooseTeam(RoomRow room, Integer requestedTeamNo) {
		if (requestedTeamNo != null) {
			if (requestedTeamNo < 1 || requestedTeamNo > 2) {
				throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "TEAM_NO_INVALID");
			}
			return requestedTeamNo;
		}
		int teamOneCount = repository.countTeam(room.id(), 1);
		int teamTwoCount = repository.countTeam(room.id(), 2);
		if (teamOneCount < room.slotsPerTeam() && teamOneCount <= teamTwoCount) {
			return 1;
		}
		if (teamTwoCount < room.slotsPerTeam()) {
			return 2;
		}
		if (teamOneCount < room.slotsPerTeam()) {
			return 1;
		}
		throw conflict("ROOM_FULL");
	}

	private String newRoomCode() {
		return UUID.randomUUID().toString().replace("-", "").substring(0, 8).toUpperCase(Locale.ROOT);
	}

	private void ensureContentCatalogConfigured() {
		if (!CATALOG_HASH.matcher(contentCatalogHash).matches()) {
			throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "CONTENT_CATALOG_NOT_CONFIGURED");
		}
	}

	private ResponseStatusException conflict(String code) {
		return new ResponseStatusException(HttpStatus.CONFLICT, code);
	}
}
