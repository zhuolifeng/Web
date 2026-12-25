# 作业 10　好友在读

书城登录用户通过 `GET /api/v1/recommend/books` 获取一、二度好友买过的书。对同一本书，每位好友只计一次。图中的已购书、书城已付款的书和已经删除的书都会被排除。

## 运行与复现

本包按原工程相对路径收录本次涉及的源码、脚本、配置与截图。图数据库可以单独运行。前后端部分在原书城工程中运行，沿用原有登录、MySQL、购物车和图书详情模块。

在工程根目录执行以下命令。环境为 Docker Compose、MySQL 8、JDK 17+、Maven、Node.js 和 Python 3。MySQL 沿用书城的数据源账号和密码，演示库单独创建。

```bash
bash hw10-neo4j/scripts/run_all.sh
docker compose -f backend/redis/docker-compose.yml up -d
docker compose -f backend/kafka/docker-compose.yml up -d
mysql -uroot -p -e 'CREATE DATABASE IF NOT EXISTS bookstore_hw10 CHARACTER SET utf8mb4;'
mvn -f backend/pom.xml -DskipTests package
java -jar backend/target/bookstore-backend-0.0.1-SNAPSHOT.jar \
  '--spring.datasource.url=jdbc:mysql://localhost:3306/bookstore_hw10?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai' \
  --bookstore.kafka.order-topic=hw10-test-orders --bookstore.kafka.consumer-group=hw10-test
```

另开终端，在工程根目录执行以下命令。

```bash
python3 hw10-neo4j/scripts/verify_api.py --register
cd frontend
npm ci
npm start
```

打开 [好友在读](http://localhost:3000/recommendations)，使用本地演示账号 `hw10demo` 和密码 `demo2026` 登录。已注册可省略 `--register`。验证脚本以初始图和该账号尚未在 MySQL 下单为前提。

## 图谱与查询

[初始化脚本](scripts/01_init.cypher) 为 `User.username` 和 `Book.bookId` 添加唯一约束。重复执行 `MERGE` 后仍有 6 个用户、6 本书、6 条好友关系和 13 条购买关系。书号、书名与原工程 `data.sql` 一致。

打开 [Neo4j Browser](http://localhost:7474/browser/)，连接 `bolt://localhost:7687`。本地默认账号为 `neo4j`，密码为 `bookstore10`。首次初始化前可通过 `NEO4J_PASSWORD` 修改，启动后端时需使用同一值。在 Browser 中分别执行两条查询可复现全图与首本书的路径。

```cypher
MATCH p = (:User)-[:FRIEND_OF|PURCHASED]->() RETURN p;
```

```cypher
MATCH p = (:User {username:'hw10demo'})-[:FRIEND_OF*1..2]-(:User)-[:PURCHASED]->(:Book {bookId:4}) RETURN p;
```

![Neo4j Browser 全图](evidence/01-neo4j-browser.png)

![三体的五条路径与四位购买者](evidence/01b-three-body-paths.png)

## 代码与结果

- `backend/pom.xml` 引入 Spring Data Neo4j。`backend/src/main/resources/recommendations.properties` 配置 Bolt。`com.bookstore.recommendation` 包中的 `GraphConfig` 将图仓储和 JPA 事务分开，`GraphUser` 和 `GraphBook` 映射节点与关系。
- `RecommendationRepository` 用 `@Query` 和 `$username` 查找 1 至 2 跳好友。`WITH DISTINCT` 去掉重复路径，`WHERE NOT` 排除图中已购，`count(DISTINCT f)` 按不同好友数降序排名，同分按书号升序。
- `RecommendationController` 从登录身份获取用户名和用户 ID。`RecommendationService` 用 `BookRepository.findUnpurchased` 一次批量查询 MySQL，核对当前书目及本人已支付订单，按图查询顺序返回。好友购买数据来自初始化图，未自动同步其他用户的新订单。
- `frontend/src/services/bookService.js` 通过现有 HTTP 客户端调用接口。`App.js` 与 `components/Layout.js` 注册入口和登录保护。`pages/RecommendationsPage.js` 渲染书单并链接到 `/book/{bookId}`。

| 书名 | 好友购买数 | 购买者 |
| --- | ---: | --- |
| 三体（全集） | 4 | bob、chen、dana、eva |
| 活着 | 3 | bob、chen、dana |
| 小王子 | 2 | chen、dana |
| 设计中的设计 | 1 | eva |

`hw10demo` 已买《百年孤独》。只有三度好友 finn 买过《追风筝的人》。两本均未出现。可核对 [图数据库输出](evidence/graph-check.txt) 与 [登录和接口验证](evidence/api-check.txt)。

![书城好友在读](evidence/02-recommendations.png)

![点击三体后的详情页](evidence/03-detail.png)
