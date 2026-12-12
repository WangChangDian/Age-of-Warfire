package com.warfire.backend.room;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.List;
import java.util.UUID;

import tools.jackson.databind.ObjectMapper;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class GameServerAllocator {

	private final ObjectMapper objectMapper;
	private final String agentUrl;
	private final String agentToken;
	private final String staticHost;
	private final int staticPort;
	private final String resultCallbackBaseUrl;
	private final String internalResultToken;
	private final HttpClient client;

	public GameServerAllocator(
			ObjectMapper objectMapper,
			@Value("${warfire.game-server.agent-url:}") String agentUrl,
			@Value("${warfire.game-server.agent-token:}") String agentToken,
			@Value("${warfire.game-server.host:127.0.0.1}") String staticHost,
			@Value("${warfire.game-server.port:17777}") int staticPort,
			@Value("${warfire.game-server.result-callback-base-url:}") String resultCallbackBaseUrl,
			@Value("${warfire.internal.result-token:}") String internalResultToken) {
		this.objectMapper = objectMapper;
		this.agentUrl = agentUrl == null ? "" : agentUrl.trim();
		this.agentToken = agentToken == null ? "" : agentToken;
		this.staticHost = staticHost;
		this.staticPort = staticPort;
		this.resultCallbackBaseUrl = resultCallbackBaseUrl == null ? "" : resultCallbackBaseUrl;
		this.internalResultToken = internalResultToken == null ? "" : internalResultToken;
		this.client = HttpClient.newBuilder()
				.connectTimeout(Duration.ofSeconds(5))
				.build();
	}

	public Allocation allocate(AllocationRequest request) {
		if (agentUrl.isEmpty()) {
			return new Allocation(staticHost, staticPort, "static://" + staticHost + ":" + staticPort);
		}
		try {
			String endpoint = agentUrl.replaceAll("/+$", "") + "/internal/v1/game-servers";
			HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(endpoint))
					.timeout(Duration.ofSeconds(10))
					.header("Content-Type", "application/json")
					.POST(HttpRequest.BodyPublishers.ofString(objectMapper.writeValueAsString(request)));
			if (!agentToken.isEmpty()) {
				builder.header("X-Warfire-Agent-Token", agentToken);
			}
			HttpResponse<String> response = client.send(builder.build(), HttpResponse.BodyHandlers.ofString());
			if (response.statusCode() != 201) {
				throw new IllegalStateException("game server agent returned HTTP " + response.statusCode());
			}
			AgentAllocation payload = objectMapper.readValue(response.body(), AgentAllocation.class);
			if (payload.host() == null || payload.host().isBlank()
					|| payload.port() < 1 || payload.port() > 65535
					|| payload.instanceId() == null || payload.instanceId().isBlank()) {
				throw new IllegalStateException("game server agent returned an invalid allocation");
			}
			return new Allocation(payload.host(), payload.port(), payload.instanceId());
		} catch (IOException ex) {
			throw new IllegalStateException("failed to allocate game server", ex);
		} catch (InterruptedException ex) {
			Thread.currentThread().interrupt();
			throw new IllegalStateException("game server allocation interrupted", ex);
		}
	}

	public void release(String instanceId) {
		if (instanceId == null || instanceId.isBlank() || instanceId.startsWith("static://") || agentUrl.isEmpty()) {
			return;
		}
		try {
			String endpoint = agentUrl.replaceAll("/+$", "") + "/internal/v1/game-servers/"
					+ java.net.URLEncoder.encode(instanceId, java.nio.charset.StandardCharsets.UTF_8) + "/stop";
			HttpRequest.Builder builder = HttpRequest.newBuilder(URI.create(endpoint))
					.timeout(Duration.ofSeconds(5))
					.header("Content-Type", "application/json")
					.POST(HttpRequest.BodyPublishers.ofString("{}"));
			if (!agentToken.isEmpty()) {
				builder.header("X-Warfire-Agent-Token", agentToken);
			}
			client.send(builder.build(), HttpResponse.BodyHandlers.discarding());
		} catch (IOException ex) {
			// Compensation is best-effort; the original start failure remains authoritative.
		} catch (InterruptedException ex) {
			Thread.currentThread().interrupt();
		}
	}

	public record PlayerSpec(
			@com.fasterxml.jackson.annotation.JsonProperty("player_id") String playerId,
			@com.fasterxml.jackson.annotation.JsonProperty("simulation_player_id") int simulationPlayerId,
			@com.fasterxml.jackson.annotation.JsonProperty("team_id") int teamId,
			@com.fasterxml.jackson.annotation.JsonProperty("team_slot") int teamSlot,
			@com.fasterxml.jackson.annotation.JsonProperty("civilization_id") String civilizationId,
			@com.fasterxml.jackson.annotation.JsonProperty("spawn_id") String spawnId,
			String controller) {
	}

	public record AllocationRequest(
			@com.fasterxml.jackson.annotation.JsonProperty("match_id") String matchId,
			@com.fasterxml.jackson.annotation.JsonProperty("map_id") String mapId,
			@com.fasterxml.jackson.annotation.JsonProperty("map_revision") int mapRevision,
			@com.fasterxml.jackson.annotation.JsonProperty("rng_seed") long rngSeed,
			@com.fasterxml.jackson.annotation.JsonProperty("content_catalog_hash") String contentCatalogHash,
			@com.fasterxml.jackson.annotation.JsonProperty("protocol_version") int protocolVersion,
			@com.fasterxml.jackson.annotation.JsonProperty("tick_rate") int tickRate,
			List<PlayerSpec> players,
			@com.fasterxml.jackson.annotation.JsonProperty("result_callback_url") String resultCallbackUrl,
			@com.fasterxml.jackson.annotation.JsonProperty("result_callback_token") String resultCallbackToken) {
	}

	public record Allocation(String host, int port, String instanceId) {
	}

	private record AgentAllocation(
			@com.fasterxml.jackson.annotation.JsonProperty("instance_id") String instanceId,
			String host,
			int port) {
	}
}
