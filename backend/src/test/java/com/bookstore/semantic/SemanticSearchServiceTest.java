package com.bookstore.semantic;

import com.bookstore.entity.Book;
import com.bookstore.exception.BusinessException;
import com.bookstore.repository.BookRepository;
import com.bookstore.semantic.SemanticClient.Hit;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class SemanticSearchServiceTest {
    private final SemanticClient client = mock(SemanticClient.class);
    private final BookRepository catalog = mock(BookRepository.class);
    private final SemanticSearchService service = new SemanticSearchService(client, catalog);

    private Book book(long id, String price) {
        Book book = new Book();
        book.setId(id);
        book.setCategory("计算机技术");
        book.setPrice(price);
        return book;
    }

    @Test
    void pushesBothFiltersIntoMilvusAndPreservesRankAfterOneDatabaseRead() {
        when(client.search("多机容错", 4, "category == \"计算机技术\" and price <= 128.00"))
                .thenReturn(List.of(new Hit(9, .8), new Hit(10, .7), new Hit(11, .6), new Hit(12, .5)));
        // 10 号已删除，12 号在建索引后涨价。
        when(catalog.findAllById(List.of(9L, 10L, 11L, 12L))).thenReturn(List.of(
                book(11, "¥49.00"), book(12, "129"), book(9, "￥128.00")));
        var results = service.search(" 多机容错 ", "计算机技术", new BigDecimal("128.00"), 4);
        assertEquals(List.of(9L, 11L), results.stream().map(SemanticSearchService.Match::bookId).toList());
        assertEquals(.8, results.get(0).score());
        verify(catalog).findAllById(List.of(9L, 10L, 11L, 12L));
        verifyNoMoreInteractions(catalog);
    }

    @Test
    void emptySearchAvoidsDatabaseAndZeroIsAValidPrice() {
        assertTrue(service.search("问题", null, BigDecimal.ZERO, 1).isEmpty());
        verify(client).search("问题", 1, "price <= 0");
        verifyNoInteractions(catalog);
    }

    @Test
    void rejectsInvalidInputsBeforeEmbedding() {
        for (String value : List.of("", "   ", "问".repeat(301))) {
            assertEquals(400, assertThrows(BusinessException.class,
                    () -> service.search(value, null, null, 3)).getCode());
        }
        assertThrows(BusinessException.class, () -> service.search("书", "含引号\"", null, 2));
        assertThrows(BusinessException.class, () -> service.search("书", null, new BigDecimal("-1"), 3));
        assertThrows(BusinessException.class, () -> service.search("书", null, null, 21));
        verifyNoInteractions(client, catalog);
    }
}
