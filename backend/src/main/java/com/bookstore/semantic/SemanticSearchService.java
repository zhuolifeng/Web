package com.bookstore.semantic;

import com.bookstore.entity.Book;
import com.bookstore.exception.BusinessException;
import com.bookstore.repository.BookRepository;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Function;
import java.util.stream.Collectors;

@Service
public class SemanticSearchService {
    private final SemanticClient client;
    private final BookRepository catalog;

    public SemanticSearchService(SemanticClient client, BookRepository catalog) {
        this.client = client;
        this.catalog = catalog;
    }

    public record Match(long bookId, String title, String author, String category, String description,
                        String price, String coverImg, double score) {}

    public List<Match> search(String q, String category, BigDecimal maxPrice, int topK) {
        String query = q.strip();
        if (query.isBlank() || query.length() > 300 || topK < 1 || topK > 20) {
            throw new BusinessException(400, "请输入 1 至 300 字的描述，返回数量应为 1 至 20");
        }
        String group = category == null ? "" : category.strip();
        var filters = new ArrayList<String>();
        if (!group.isEmpty()) {
            // 只允许分类名中的普通字符，不接受引号、转义符或表达式。
            if (!group.matches("[\\p{L}\\p{N} ·_/-]{1,64}")) {
                throw new BusinessException(400, "分类名称不合法");
            }
            filters.add("category == \"" + group + "\"");
        }
        if (maxPrice != null) {
            if (maxPrice.signum() < 0 || maxPrice.scale() > 2 ||
                    maxPrice.compareTo(BigDecimal.valueOf(9999999)) > 0) {
                throw new BusinessException(400, "价格范围为 0 至 9999999 元，最多两位小数");
            }
            filters.add("price <= " + maxPrice.toPlainString());
        }

        var hits = client.search(query, topK, String.join(" and ", filters));
        if (hits.isEmpty()) return List.of();
        // 只回表一次。按向量库的排名还原结果，忽略已删除或已不满足筛选条件的书。
        var ids = hits.stream().map(SemanticClient.Hit::bookId).toList();
        var books = catalog.findAllById(ids).stream().collect(Collectors.toMap(Book::getId, Function.identity()));
        List<Match> results = new ArrayList<>();
        for (var hit : hits) {
            Book book = books.get(hit.bookId());
            if (book == null || (!group.isEmpty() && !group.equals(book.getCategory()))) continue;
            if (maxPrice != null && !withinBudget(book.getPrice(), maxPrice)) continue;
            results.add(new Match(book.getId(), book.getTitle(), book.getAuthor(), book.getCategory(),
                    book.getDescription(), book.getPrice(), book.getCoverImg(), hit.score()));
        }
        return results;
    }

    private boolean withinBudget(String price, BigDecimal maxPrice) {
        if (price == null) return false;
        try {
            return new BigDecimal(price.strip().replaceFirst("^[¥￥]", "").replace(",", ""))
                    .compareTo(maxPrice) <= 0;
        } catch (NumberFormatException ex) {
            return false;
        }
    }
}
