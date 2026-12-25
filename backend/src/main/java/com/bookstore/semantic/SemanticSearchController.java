package com.bookstore.semantic;

import com.bookstore.dto.ApiResponse;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

import java.math.BigDecimal;
import java.util.List;

@RestController
public class SemanticSearchController {
    private final SemanticSearchService service;

    public SemanticSearchController(SemanticSearchService service) {
        this.service = service;
    }

    @GetMapping("/api/v1/books/semantic-search")
    public ApiResponse<List<SemanticSearchService.Match>> search(
            @RequestParam(defaultValue = "") String q,
            @RequestParam(required = false) String category,
            @RequestParam(required = false) BigDecimal maxPrice,
            @RequestParam(defaultValue = "3") int topK) {
        return ApiResponse.ok(service.search(q, category, maxPrice, topK));
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    @ResponseStatus(HttpStatus.BAD_REQUEST)
    public ApiResponse<Void> invalidNumber() {
        return ApiResponse.fail(400, "请检查最高价和返回数量的格式");
    }
}
