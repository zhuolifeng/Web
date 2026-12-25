package com.bookstore.recommendation;

import com.bookstore.entity.Book;
import com.bookstore.exception.BusinessException;
import com.bookstore.recommendation.RecommendationRepository.RankedBook;
import com.bookstore.repository.BookRepository;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessResourceFailureException;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class RecommendationServiceTest {
    private final RecommendationRepository graph = mock(RecommendationRepository.class);
    private final BookRepository catalog = mock(BookRepository.class);
    private final RecommendationService service = new RecommendationService(graph, catalog);

    @Test
    void keepsGraphOrderAndOmitsUnavailableOrPurchasedBooks() {
        when(graph.recommend("chen")).thenReturn(List.of(
                new RankedBook(7L, 3), new RankedBook(3L, 2), new RankedBook(1L, 1)));
        Book first = new Book();
        first.setId(7L);
        first.setTitle("设计中的设计");
        Book last = new Book();
        last.setId(1L);
        when(catalog.findUnpurchased(List.of(7L, 3L, 1L), 42L)).thenReturn(List.of(last, first));

        var results = service.forUser("chen", 42L);
        assertEquals(2, results.size());
        assertEquals("设计中的设计", results.get(0).title());
        assertEquals(3, results.get(0).friendCount());
        assertEquals(1L, results.get(1).bookId());
    }

    @Test
    void noFriendsSkipsCatalog() {
        assertTrue(service.forUser("new", 2L).isEmpty());
        verifyNoInteractions(catalog);
    }

    @Test
    void graphOutageDoesNotExposeDriverDetails() {
        when(graph.recommend("bob")).thenThrow(new DataAccessResourceFailureException("driver detail"));
        var error = assertThrows(BusinessException.class, () -> service.forUser("bob", 5L));
        assertEquals(503, error.getCode());
        assertFalse(error.getMessage().contains("driver detail"));
    }
}
