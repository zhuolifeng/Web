package com.bookstore.review;

import org.springframework.data.mongodb.repository.Aggregation;
import org.springframework.data.mongodb.repository.MongoRepository;
import org.springframework.data.mongodb.repository.Query;
import org.springframework.data.mongodb.repository.Update;

import java.util.List;
import java.util.Optional;

public interface ReviewRepository extends MongoRepository<Review, String> {
    record Stats(Long bookId, double averageRating, long reviewCount, long totalReplies) {}

    List<Review> findByBookIdOrderByCreatedAtDescIdAsc(Long bookId);

    /** 与 hw9-mongodb/scripts/02_aggregate.js 相同的管道。没有评价时返回空。 */
    @Aggregation(pipeline = {
            "{ $match: { bookId: ?0 } }",
            """
            { $facet: {
                scores: [
                  { $group: { _id: "$bookId", averageRating: { $avg: "$rating" }, reviewCount: { $sum: 1 } } }
                ],
                replies: [ { $unwind: "$replies" }, { $count: "total" } ]
            } }
            """,
            "{ $unwind: \"$scores\" }",
            """
            { $project: {
                _id: 0, bookId: "$scores._id", averageRating: "$scores.averageRating",
                reviewCount: "$scores.reviewCount",
                totalReplies: { $ifNull: [ { $arrayElemAt: ["$replies.total", 0] }, 0 ] }
            } }
            """
    })
    Optional<Stats> stats(Long bookId);

    /** $push 在单个文档内是原子操作，并发回复不会互相覆盖。返回修改的文档数。 */
    @Query("{ _id: ?0, bookId: ?1 }")
    @Update("{ $push: { replies: ?2 } }")
    long pushReply(String reviewId, Long bookId, Review.Reply reply);
}
