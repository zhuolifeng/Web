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
// 读出原始文档另算一遍来核对。书城网页会新增评价，因此不写死数字。
for (const bookId of [4, 3]) {
  const docs = reviews.find({ bookId }).toArray();
  const [row] = reviews.aggregate(pipeline(bookId)).toArray();
  assert.strictEqual(row.bookId, bookId);
  assert.strictEqual(row.reviewCount, docs.length);
  assert.ok(Math.abs(row.averageRating - docs.reduce((sum, d) => sum + d.rating, 0) / docs.length) < 1e-9);
  assert.strictEqual(row.totalReplies, docs.reduce((sum, d) => sum + d.replies.length, 0));
}
assert.strictEqual(0, reviews.aggregate(pipeline(-1)).toArray().length);
print("PASS   bookId=4  /  bookId=3  /  无评论");
