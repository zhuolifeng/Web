SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties RETURN * ORDER BY name;
MATCH (n) RETURN labels(n) AS node, count(*) AS total ORDER BY node;
MATCH ()-[r]->() RETURN type(r) AS relationship, count(*) AS total ORDER BY relationship;

MATCH (me:User {username:'hw10demo'})-[:FRIEND_OF*1..2]-(f:User)
WHERE f <> me
WITH DISTINCT me, f
MATCH (f)-[:PURCHASED]->(b:Book)
WHERE NOT (me)-[:PURCHASED]->(b)
RETURN b.bookId AS bookId, b.title AS title, count(DISTINCT f) AS friendCount,
       collect(DISTINCT f.username) AS buyers
ORDER BY friendCount DESC, bookId ASC;
