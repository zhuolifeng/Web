package com.bookstore.recommendation;

import com.bookstore.dto.ApiResponse;
import com.bookstore.recommendation.RecommendationService.Recommendation;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RestController;

import java.security.Principal;
import java.util.List;

@RestController
public class RecommendationController {
    private final RecommendationService service;

    public RecommendationController(RecommendationService service) {
        this.service = service;
    }

    @GetMapping("/api/v1/recommend/books")
    public ApiResponse<List<Recommendation>> recommend(Principal principal, @RequestAttribute Long userId) {
        return ApiResponse.ok(service.forUser(principal.getName(), userId));
    }
}
