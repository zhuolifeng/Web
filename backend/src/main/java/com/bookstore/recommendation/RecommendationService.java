package com.bookstore.recommendation;

import com.bookstore.entity.Book;
import com.bookstore.exception.BusinessException;
import com.bookstore.recommendation.RecommendationRepository.RankedBook;
import com.bookstore.repository.BookRepository;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.TransactionException;

import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;

@Service
public class RecommendationService {
    private final RecommendationRepository graph;
    private final BookRepository catalog;

    public RecommendationService(RecommendationRepository graph, BookRepository catalog) {
        this.graph = graph;
        this.catalog = catalog;
    }

    public record Recommendation(Long bookId, String title, String author, String coverImg,
                                 String category, long friendCount) {}

    public List<Recommendation> forUser(String username, Long userId) {
        List<RankedBook> ranked;
        try {
            ranked = graph.recommend(username);
        } catch (DataAccessException | TransactionException ex) {
            throw new BusinessException(503, "好友推荐暂时不可用，请稍后重试");
        }
        if (ranked.isEmpty()) return List.of();

        // 一次批量查询取最新书目信息，过滤已删除的书和用户在书城中实际支付的订单。
        List<Long> ids = ranked.stream().map(RankedBook::bookId).toList();
        Map<Long, Book> books = catalog.findUnpurchased(ids, userId).stream()
                .collect(Collectors.toMap(Book::getId, Function.identity()));
        return ranked.stream().filter(row -> books.containsKey(row.bookId())).map(row -> {
            Book book = books.get(row.bookId());
            return new Recommendation(book.getId(), book.getTitle(), book.getAuthor(),
                    book.getCoverImg(), book.getCategory(), row.friendCount());
        }).toList();
    }
}
