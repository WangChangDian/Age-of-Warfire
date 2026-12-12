package com.warfire.backend.room;

import java.util.List;
import java.util.UUID;

import com.warfire.backend.room.RoomDtos.CreateRoomRequest;
import com.warfire.backend.room.RoomDtos.JoinRoomRequest;
import com.warfire.backend.room.RoomDtos.JoinTicketResponse;
import com.warfire.backend.room.RoomDtos.ReadyRequest;
import com.warfire.backend.room.RoomDtos.RoomResponse;
import com.warfire.backend.room.RoomDtos.RoomSummaryResponse;
import com.warfire.backend.room.RoomDtos.SpectatorTicketResponse;
import com.warfire.backend.room.RoomDtos.StartMatchResponse;
import jakarta.validation.Valid;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/rooms")
public class RoomController {

	private final RoomService roomService;

	public RoomController(RoomService roomService) {
		this.roomService = roomService;
	}

	@PostMapping
	@ResponseStatus(HttpStatus.CREATED)
	public RoomResponse create(Authentication authentication, @Valid @RequestBody CreateRoomRequest request) {
		return roomService.create(playerId(authentication), request);
	}

	@GetMapping
	public List<RoomSummaryResponse> listOpen() {
		return roomService.listOpen();
	}

	@GetMapping("/{roomId}")
	public RoomResponse get(@PathVariable UUID roomId) {
		return roomService.get(roomId);
	}

	@PostMapping("/{roomId}/join")
	public RoomResponse join(Authentication authentication, @PathVariable UUID roomId,
			@RequestBody(required = false) JoinRoomRequest request) {
		Integer teamNo = request == null ? null : request.teamNo();
		return roomService.join(roomId, playerId(authentication), teamNo);
	}

	@PostMapping("/{roomId}/leave")
	public ResponseEntity<Void> leave(Authentication authentication, @PathVariable UUID roomId) {
		roomService.leave(roomId, playerId(authentication));
		return ResponseEntity.noContent().build();
	}

	@PostMapping("/{roomId}/ready")
	public RoomResponse ready(Authentication authentication, @PathVariable UUID roomId,
			@RequestBody ReadyRequest request) {
		return roomService.setReady(roomId, playerId(authentication), request.ready());
	}

	@PostMapping("/{roomId}/start")
	public StartMatchResponse start(Authentication authentication, @PathVariable UUID roomId) {
		return roomService.start(roomId, playerId(authentication));
	}

	@GetMapping("/{roomId}/join-ticket")
	public JoinTicketResponse joinTicket(Authentication authentication, @PathVariable UUID roomId) {
		return roomService.issueJoinTicket(roomId, playerId(authentication));
	}

	@GetMapping("/{roomId}/spectator-ticket")
	public SpectatorTicketResponse spectatorTicket(Authentication authentication, @PathVariable UUID roomId) {
		return roomService.issueSpectatorTicket(roomId, playerId(authentication));
	}

	private UUID playerId(Authentication authentication) {
		return (UUID) authentication.getPrincipal();
	}
}
