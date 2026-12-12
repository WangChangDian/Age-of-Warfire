package com.warfire.backend.auth;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;

@Repository
public class PlayerRepository {

	private final JdbcTemplate jdbc;

	public PlayerRepository(JdbcTemplate jdbc) {
		this.jdbc = jdbc;
	}

	@Transactional
	public PlayerIdentity createGuest() {
		UUID playerId = UUID.randomUUID();
		String guestSubject = "guest:" + playerId;
		String nickname = "指挥官-" + playerId.toString().substring(0, 8).toUpperCase();
		jdbc.update("""
				INSERT INTO player_account (id, login_provider, provider_subject)
				VALUES (?, 'GUEST', ?)
				""", playerId, guestSubject);
		jdbc.update("""
				INSERT INTO player_profile (player_id, nickname)
				VALUES (?, ?)
				""", playerId, nickname);
		return new PlayerIdentity(playerId, nickname);
	}

	public Optional<PlayerIdentity> findProfile(UUID playerId) {
		List<PlayerIdentity> rows = jdbc.query("""
				SELECT a.id, p.nickname
				FROM player_account a
				JOIN player_profile p ON p.player_id = a.id
				WHERE a.id = ? AND a.status = 'ACTIVE'
				""", (rs, rowNum) -> new PlayerIdentity(rs.getObject("id", UUID.class), rs.getString("nickname")), playerId);
		return rows.stream().findFirst();
	}

	@Transactional
	public Optional<PlayerIdentity> updateProfile(UUID playerId, String nickname) {
		int updated = jdbc.update("""
				UPDATE player_profile
				SET nickname = ?, updated_at = now()
				WHERE player_id = ?
				""", nickname, playerId);
		return updated == 0 ? Optional.empty() : findProfile(playerId);
	}
}
