package com.bookstore.review;

import com.bookstore.exception.BusinessException;
import com.bookstore.service.BookService;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessResourceFailureException;
import org.springframework.dao.DuplicateKeyException;

import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class ReviewServiceTest {
    private final ReviewRepository reviews = mock(ReviewRepository.class);
    private final BookService books = mock(BookService.class);
    private final ReviewService service = new ReviewService(reviews, books);

    @Test
    void bookWithoutReviewsHasZeroCounts() {
        when(reviews.stats(8L)).thenReturn(Optional.empty());
        when(reviews.findByBookIdOrderByCreatedAtDescIdAsc(8L)).thenReturn(List.of());
        var result = service.forBook(8L);
        assertEquals(0, result.stats().reviewCount());
        assertEquals(0, result.stats().totalReplies());
        assertTrue(result.reviews().isEmpty());
    }

    @Test
    void secondReviewByTheSameUserIsRejected() {
        when(reviews.insert(any(Review.class))).thenAnswer(call -> call.getArgument(0))
                .thenThrow(new DuplicateKeyException("E11000"));
        Review saved = service.add(4L, "bob", 5, " 好看 ");
        assertEquals("好看", saved.text());
        assertEquals("bob", saved.reviewer());
        assertEquals(409, codeOf(() -> service.add(4L, "bob", 1, "再评一次")));
    }

    @Test
    void unknownBookIsNotWritten() {
        when(books.getById(99L)).thenThrow(new BusinessException(404, "书籍不存在"));
        assertEquals(404, codeOf(() -> service.add(99L, "bob", 5, "好看")));
        verifyNoInteractions(reviews);
    }

    @Test
    void replyToUnknownReviewIs404() {
        when(reviews.pushReply(eq("missing"), eq(4L), any())).thenReturn(0L);
        assertEquals(404, codeOf(() -> service.reply(4L, "missing", "bob", "同意")));
    }

    @Test
    void mongoOutageDoesNotExposeDriverDetails() {
        when(reviews.stats(4L)).thenThrow(new DataAccessResourceFailureException("driver detail"));
        var error = assertThrows(BusinessException.class, () -> service.forBook(4L));
        assertEquals(503, error.getCode());
        assertFalse(error.getMessage().contains("driver detail"));
    }

    private static int codeOf(org.junit.jupiter.api.function.Executable action) {
        return assertThrows(BusinessException.class, action).getCode();
    }
}
