const reviews = db.getSiblingDB("bookstore_hw9").reviews;

function pipeline(bookId) {
  return [
    { $match: { bookId } },
    // 两条分支分别按评论和回复计数，避免回复多的评论被重复加权。
    { $facet: {
      scores: [
        { $group: { _id: "$bookId", averageRating: { $avg: "$rating" }, reviewCount: { $sum: 1 } } }
      ],
      replies: [
        { $unwind: "$replies" },
        { $count: "total" }
      ]
    } },
    { $unwind: "$scores" },
    { $project: {
      _id: 0, bookId: "$scores._id", averageRating: "$scores.averageRating",
      reviewCount: "$scores.reviewCount",
      totalReplies: { $ifNull: [{ $arrayElemAt: ["$replies.total", 0] }, 0] }
    } }
  ];
}

const stages = pipeline(4);
print("MongoDB " + db.version() + "   /   " + reviews.getFullName() + "   /   三体（全集）");
print("db.reviews.aggregate(");
print(require("util").inspect(stages, { depth: null, compact: 2, breakLength: 96 }));
print(")");
const result = reviews.aggregate(stages).toArray();
print("聚合结果");
printjson(result);
assert.strictEqual(1, result.length);
assert.strictEqual(4, result[0].bookId);
assert.strictEqual(6, result[0].reviewCount);
assert.strictEqual(4, result[0].averageRating);
assert.strictEqual(9, result[0].totalReplies);
assert.strictEqual(1, reviews.aggregate(pipeline(3)).next().totalReplies);
assert.strictEqual(0, reviews.aggregate(pipeline(-1)).toArray().length);
print("PASS   bookId=4  /  bookId=3  /  无评论");
