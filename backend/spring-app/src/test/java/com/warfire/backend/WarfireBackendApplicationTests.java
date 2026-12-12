package com.warfire.backend;

import com.warfire.backend.auth.TestAuthConfiguration;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.ActiveProfiles;

@SpringBootTest
@ActiveProfiles("test")
@Import(TestAuthConfiguration.class)
class WarfireBackendApplicationTests {

	@Test
	void contextLoads() {
	}

}
