package com.warfire.backend.auth;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("test")
@Import(TestAuthConfiguration.class)
class AuthProfileIntegrationTests {

	@LocalServerPort
	int port;

	@Test
	void guestCanLoginReadAndUpdateProfile() {
		RestClient client = RestClient.create("http://127.0.0.1:" + port);
		@SuppressWarnings("unchecked")
		Map<String, Object> login = client.post()
				.uri("/api/v1/auth/guest")
				.retrieve()
				.body(Map.class);
		assertThat(login).containsKeys("playerId", "nickname", "accessToken", "expiresInSeconds");
		String token = (String) login.get("accessToken");

		assertThatThrownBy(() -> client.get().uri("/api/v1/profile/me").retrieve().toBodilessEntity())
				.isInstanceOf(HttpClientErrorException.Unauthorized.class);

		@SuppressWarnings("unchecked")
		Map<String, Object> profile = client.get()
				.uri("/api/v1/profile/me")
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
				.retrieve()
				.body(Map.class);
		assertThat(profile).containsEntry("playerId", login.get("playerId"));

		@SuppressWarnings("unchecked")
		Map<String, Object> updated = client.patch()
				.uri("/api/v1/profile/me")
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
				.contentType(MediaType.APPLICATION_JSON)
				.body(Map.of("nickname", "烽火指挥官"))
				.retrieve()
				.body(Map.class);
		assertThat(updated).containsEntry("nickname", "烽火指挥官");
	}
}
