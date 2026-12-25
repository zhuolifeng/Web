// 与书城 books.id 对齐。固定 _id 仅覆盖本实验样本，重复演示不会叠加。
const reviews = db.getSiblingDB("bookstore_hw9").reviews;
const samples = [
  { _id: "hw9-01", bookId: 4, reviewer: "小林", rating: 5, text: "古筝行动那一段读得手心出汗。", replies: [
    { reviewer: "阿青", text: "我也反复读了好几次。" },
    { reviewer: "小舟", text: "那段的节奏特别紧。" },
    { reviewer: "南星", text: "读完才明白纳米材料的伏笔。" }
  ] },
  { _id: "hw9-02", bookId: 4, reviewer: "阿青", rating: 4, text: "第一本铺垫偏长，第二本很精彩。", replies: [
    { reviewer: "小林", text: "最喜欢第二本的结尾。" }
  ] },
  { _id: "hw9-03", bookId: 4, reviewer: "小舟", rating: 5, text: "黑暗森林的比喻让人难忘。", replies: [
    { reviewer: "南星", text: "解释了为什么宇宙如此安静。" },
    { reviewer: "阿青", text: "猜疑链也很关键。" }
  ] },
  { _id: "hw9-04", bookId: 4, reviewer: "南星", rating: 3, text: "更想看到普通人的生活细节。", replies: [
    { reviewer: "清和", text: "危机纪元的日常可以再展开。" }
  ] },
  { _id: "hw9-05", bookId: 4, reviewer: "清和", rating: 5, text: "读完又回去看了开篇的红岸基地。", replies: [
    { reviewer: "小林", text: "第二遍看有新发现。" },
    { reviewer: "小舟", text: "一切都从那次回复开始。" }
  ] },
  // 同书空数组仍参与均分，另一本书用来验证 $match。
  { _id: "hw9-06", bookId: 4, reviewer: "晓雨", rating: 2, text: "时间跨度太大，有点跟不上。", replies: [] },
  { _id: "hw9-07", bookId: 3, reviewer: "阿青", rating: 5, text: "福贵的故事读完很久都忘不了。", replies: [
    { reviewer: "小舟", text: "结尾那头牛让我很难过。" }
  ] }
];
reviews.createIndex({ bookId: 1 });
const write = reviews.bulkWrite(samples.map(doc => ({
  replaceOne: { filter: { _id: doc._id }, replacement: doc, upsert: true }
})));
print("MongoDB " + db.version() + "   /   " + reviews.getFullName());
print("upserted=" + write.upsertedCount + "   matched=" + write.matchedCount);
printjson(reviews.findOne({ _id: "hw9-01" }));
print("id        bookId    reviewer    rating    replies");
reviews.find().sort({ _id: 1 }).forEach(r => print(
  r._id + "      " + r.bookId + "       " + r.reviewer + "          " + r.rating + "         " + r.replies.length
));
