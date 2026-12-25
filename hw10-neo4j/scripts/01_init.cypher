// 独立的 Neo4j 实验库。用户名与登录名一致，书号、书名取自书城 data.sql。
CREATE CONSTRAINT unique_username IF NOT EXISTS FOR (u:User) REQUIRE u.username IS UNIQUE;
CREATE CONSTRAINT unique_book_id IF NOT EXISTS FOR (b:Book) REQUIRE b.bookId IS UNIQUE;

UNWIND ['hw10demo', 'bob', 'chen', 'dana', 'eva', 'finn'] AS name
MERGE (:User {username: name});

UNWIND [
  [1,'百年孤独'], [3,'活着'], [4,'三体（全集）'],
  [6,'小王子'], [7,'设计中的设计'], [8,'追风筝的人']
] AS row
MERGE (b:Book {bookId: row[0]})
SET b.title = row[1];

// 每对好友只存一条边，查询时忽略方向。dana 有两条到达路径，finn 在第三度。
UNWIND [
  ['hw10demo','bob'], ['chen','hw10demo'],
  ['bob','dana'], ['chen','dana'], ['chen','eva'], ['eva','finn']
] AS pair
MATCH (a:User {username: pair[0]}), (b:User {username: pair[1]})
MERGE (a)-[:FRIEND_OF]-(b);

// 1 号书已购，8 号书只有三度好友购买。
UNWIND [
  ['hw10demo',[1]], ['bob',[1,4,3]], ['chen',[4,3,6]],
  ['dana',[4,3,6]], ['eva',[4,7]], ['finn',[8]]
] AS row
MATCH (u:User {username: row[0]})
UNWIND row[1] AS id
MATCH (b:Book {bookId: id})
MERGE (u)-[:PURCHASED]->(b);
