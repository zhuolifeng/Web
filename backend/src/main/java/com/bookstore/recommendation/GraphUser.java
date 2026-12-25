package com.bookstore.recommendation;

import org.springframework.data.neo4j.core.schema.Id;
import org.springframework.data.neo4j.core.schema.Node;
import org.springframework.data.neo4j.core.schema.Relationship;

import java.util.List;

@Node("User")
public record GraphUser(
        @Id String username,
        @Relationship(type = "FRIEND_OF") List<GraphUser> friends,
        @Relationship(type = "PURCHASED") List<GraphBook> purchases) {}
