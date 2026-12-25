package com.bookstore.semantic;

import com.bookstore.exception.BusinessException;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.web.client.RestTemplateBuilder;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

@Component
public class SemanticClient {
    private static final Logger log = LoggerFactory.getLogger(SemanticClient.class);
    private final RestTemplate http;
    private final ObjectMapper mapper;
    private final String embeddingUrl;
    private final String milvusUrl;

    public SemanticClient(RestTemplateBuilder builder, ObjectMapper mapper,
                          @Value("${EMBEDDING_URL:http://127.0.0.1:8112}") String embeddingUrl,
                          @Value("${MILVUS_URL:http://127.0.0.1:19530}") String milvusUrl) {
        this.http = builder.setConnectTimeout(Duration.ofSeconds(2))
                .setReadTimeout(Duration.ofSeconds(10)).build();
        this.mapper = mapper;
        this.embeddingUrl = embeddingUrl;
        this.milvusUrl = milvusUrl;
    }

    record Hit(long bookId, double score) {}

    List<Hit> search(String query, int topK, String filter) {
        JsonNode vector = post(embeddingUrl + "/embed", Map.of("texts", List.of(query), "query", true))
                .path("vectors").path(0);
        if (!vector.isArray() || vector.size() != 512) {
            throw new BusinessException(503, "语义模型返回的向量维度异常");
        }
        JsonNode result = post(milvusUrl + "/v2/vectordb/entities/search", Map.of(
                "collectionName", "book_vectors", "annsField", "embedding",
                "data", List.of(vector), "limit", topK, "filter", filter,
                "outputFields", List.of("book_id"),
                "searchParams", Map.of("metricType", "COSINE", "params", Map.of("ef", 64))));
        if (result.path("code").asInt(-1) != 0 || !result.path("data").isArray()) {
            log.warn("Milvus search failed: {}", result.path("message").asText());
            throw new BusinessException(503, "向量检索失败，请检查集合及索引状态");
        }
        List<Hit> hits = new ArrayList<>();
        for (JsonNode row : result.path("data")) {
            long id = row.path("book_id").asLong();
            if (id <= 0 || !row.path("distance").isNumber()) {
                throw new BusinessException(503, "向量库返回的书号或分数异常");
            }
            // Milvus 在 COSINE 模式下将相似度放在 distance 中，结果已按降序排列。
            hits.add(new Hit(id, row.get("distance").asDouble()));
        }
        return hits;
    }

    private JsonNode post(String url, Object body) {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        try {
            // 按 UTF-8 字节发送，供本地模型服务通过 Content-Length 读取完整请求。
            var request = new HttpEntity<>(mapper.writeValueAsBytes(body), headers);
            JsonNode response = http.postForObject(url, request, JsonNode.class);
            if (response != null) return response;
        } catch (JsonProcessingException | RestClientException ex) {
            log.warn("Semantic search dependency failed: {}", ex.getMessage());
        }
        throw new BusinessException(503, "语义搜书暂时不可用，请检查模型服务和 Milvus");
    }
}
