package com.warfire.backend.profile;

import java.util.UUID;

import com.warfire.backend.auth.PlayerIdentity;
import com.warfire.backend.auth.PlayerRepository;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import org.springframework.http.HttpStatus;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/v1/profile")
public class ProfileController {

	private final PlayerRepository playerRepository;

	public ProfileController(PlayerRepository playerRepository) {
		this.playerRepository = playerRepository;
	}

	@GetMapping("/me")
	public ProfileResponse me(Authentication authentication) {
		return playerRepository.findProfile((UUID) authentication.getPrincipal())
				.map(ProfileController::toResponse)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "PROFILE_NOT_FOUND"));
	}

	@PatchMapping("/me")
	public ProfileResponse update(Authentication authentication, @Valid @RequestBody UpdateProfileRequest request) {
		return playerRepository.updateProfile((UUID) authentication.getPrincipal(), request.nickname())
				.map(ProfileController::toResponse)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "PROFILE_NOT_FOUND"));
	}

	private static ProfileResponse toResponse(PlayerIdentity identity) {
		return new ProfileResponse(identity.playerId(), identity.nickname());
	}

	public record ProfileResponse(UUID playerId, String nickname) {
	}

	public record UpdateProfileRequest(@NotBlank @Size(min = 2, max = 32) String nickname) {
	}
}
