package com.warfire.backend.auth;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;

@TestConfiguration
public class TestAuthConfiguration {

	@Bean
	@Primary
	AuthTokenStore inMemoryAuthTokenStore() {
		return new InMemoryAuthTokenStore();
	}
}
