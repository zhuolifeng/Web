package com.bookstore.review;

import com.bookstore.dto.ApiResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import org.springframework.web.bind.annotation.*;

import java.security.Principal;

/** GET 沿用 /api/v1/book/** 的公开访问规则，两个 POST 需要登录。评论人取自登录身份。 */
@RestController
@RequestMapping("/api/v1/book/{bookId}/reviews")
public class ReviewController {
    private final ReviewService service;

    public ReviewController(ReviewService service) {
        this.service = service;
    }

    public record ReviewRequest(
            @NotNull(message = "请选择评分") @Min(value = 1, message = "评分为 1 到 5")
            @Max(value = 5, message = "评分为 1 到 5") Integer rating,
            @NotBlank(message = "请填写评价") @Size(max = 500, message = "评价不超过 500 字") String text) {}

    public record ReplyRequest(
            @NotBlank(message = "请填写回复") @Size(max = 300, message = "回复不超过 300 字") String text) {}

    @GetMapping
    public ApiResponse<ReviewService.BookReviews> list(@PathVariable Long bookId) {
        return ApiResponse.ok(service.forBook(bookId));
    }

    @PostMapping
    public ApiResponse<Review> add(@PathVariable Long bookId, @Valid @RequestBody ReviewRequest body,
                                   Principal principal) {
        return ApiResponse.ok("评价成功", service.add(bookId, principal.getName(), body.rating(), body.text()));
    }

    @PostMapping("/{reviewId}/replies")
    public ApiResponse<Void> reply(@PathVariable Long bookId, @PathVariable String reviewId,
                                   @Valid @RequestBody ReplyRequest body, Principal principal) {
        service.reply(bookId, reviewId, principal.getName(), body.text());
        return ApiResponse.ok("回复成功", null);
    }
}
