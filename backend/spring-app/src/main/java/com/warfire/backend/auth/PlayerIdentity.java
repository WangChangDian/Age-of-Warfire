package com.warfire.backend.auth;

import java.util.UUID;

public record PlayerIdentity(UUID playerId, String nickname) {
}
