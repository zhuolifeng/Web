package com.bookstore.review;

import com.bookstore.exception.BusinessException;
import com.bookstore.review.ReviewRepository.Stats;
import com.bookstore.service.BookService;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.List;
import java.util.function.Supplier;

@Service
public class ReviewService {
    private final ReviewRepository reviews;
    private final BookService books;

    public ReviewService(ReviewRepository reviews, BookService books) {
        this.reviews = reviews;
        this.books = books;
    }

    public record BookReviews(Stats stats, List<Review> reviews) {}

    public BookReviews forBook(Long bookId) {
        return mongo(() -> new BookReviews(
                reviews.stats(bookId).orElse(new Stats(bookId, 0, 0, 0)),
                reviews.findByBookIdOrderByCreatedAtDescIdAsc(bookId)));
    }

    public Review add(Long bookId, String username, int rating, String text) {
        books.getById(bookId); // 书不存在时抛 404
        // 主键由书号和用户名组成，由数据库保证每人每本书只有一条评分。
        Review review = new Review("web-" + bookId + "-" + username, bookId, username, rating,
                text.strip(), List.of(), Instant.now());
        return mongo(() -> {
            try {
                return reviews.insert(review);
            } catch (DuplicateKeyException ex) {
                throw new BusinessException(409, "你已经评价过这本书");
            }
        });
    }

    public void reply(Long bookId, String reviewId, String username, String text) {
        var reply = new Review.Reply(username, text.strip(), Instant.now());
        if (mongo(() -> reviews.pushReply(reviewId, bookId, reply)) == 0) {
            throw new BusinessException(404, "评价不存在");
        }
    }

    private static <T> T mongo(Supplier<T> action) {
        try {
            return action.get();
        } catch (DataAccessException ex) {
            throw new BusinessException(503, "图书评价暂时不可用，请稍后重试");
        }
    }
}
