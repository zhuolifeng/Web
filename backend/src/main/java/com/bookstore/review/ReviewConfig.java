package com.bookstore.review;

import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.PropertySource;

@Configuration
@PropertySource("classpath:reviews.properties")
public class ReviewConfig {}
