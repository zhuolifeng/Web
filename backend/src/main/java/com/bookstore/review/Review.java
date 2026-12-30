package com.bookstore.review;

import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.Instant;
import java.util.List;

/** 一条评价对应一个文档，回复内嵌在 replies 数组中。样本数据没有 createdAt。 */
@Document("reviews")
public record Review(@Id String id, Long bookId, String reviewer, Integer rating, String text,
                     List<Reply> replies, Instant createdAt) {

    public record Reply(String reviewer, String text, Instant createdAt) {}
}
