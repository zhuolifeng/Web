package com.bookstore.recommendation;

import org.springframework.data.neo4j.repository.Neo4jRepository;
import org.springframework.data.neo4j.repository.query.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;

public interface RecommendationRepository extends Neo4jRepository<GraphBook, Long> {
    record RankedBook(Long bookId, long friendCount) {}

    @Query("""
            MATCH (me:User {username: $username})-[:FRIEND_OF*1..2]-(f:User)
            WHERE f <> me
            WITH DISTINCT me, f
            MATCH (f)-[:PURCHASED]->(b:Book)
            WHERE NOT (me)-[:PURCHASED]->(b)
            RETURN b.bookId AS bookId, count(DISTINCT f) AS friendCount
            ORDER BY friendCount DESC, bookId ASC
            """)
    List<RankedBook> recommend(@Param("username") String username);
}
