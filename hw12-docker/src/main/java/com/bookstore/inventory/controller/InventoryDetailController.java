package com.bookstore.inventory.controller;

import java.math.BigDecimal;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
public class InventoryDetailController {
    private final JdbcTemplate jdbc;
    private final StringRedisTemplate redis;

    public InventoryDetailController(JdbcTemplate jdbc, StringRedisTemplate redis) {
        this.jdbc = jdbc;
        this.redis = redis;
    }

    record Detail(long bookId, String title, BigDecimal price, int stock, long views) {}

    // 库存随扣减而变化，实时读 MySQL。Redis 原子计数只记录成功的详情查询。
    @GetMapping("/api/inventory/{bookId}")
    public Detail detail(@PathVariable long bookId) {
        var rows = jdbc.queryForList("SELECT title, price, stock FROM inventory WHERE book_id = ?", bookId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "书籍不存在");
        }
        var row = rows.get(0);
        long views = redis.opsForValue().increment("inventory:views:" + bookId);
        return new Detail(bookId, (String) row.get("title"), (BigDecimal) row.get("price"),
                (Integer) row.get("stock"), views);
    }
}
