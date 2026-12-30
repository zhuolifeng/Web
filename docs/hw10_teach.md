# 作业 10 讲解　Neo4j 多跳推荐与书城「好友在读」

> 先看 [推荐页面](../hw10-neo4j/evidence/02-recommendations.png)，再看 [《三体》对应的好友路径](../hw10-neo4j/evidence/01b-three-body-paths.png)。页面显示 4 位好友买过，图查询却返回 5 条路径。答辩时可以从这个差异讲起。
>
> 第一部分给出全流程命令，第二部分对照 5 个评分点，第三部分讲常见追问。除特别说明外，命令都从工程根目录执行。代码只标明所在文件，讲解时在编辑器中打开即可。

## 先记住演示结果

使用 `hw10demo` 登录书城，点击左侧「好友在读」。初始推荐如下。

| 排名 | 书号 | 标题 | 购买者 | 购买人数 |
| ---: | ---: | --- | --- | ---: |
| 1 | 4 | 三体（全集） | bob、chen、dana、eva | 4 |
| 2 | 3 | 活着 | bob、chen、dana | 3 |
| 3 | 6 | 小王子 | chen、dana | 2 |
| 4 | 7 | 设计中的设计 | eva | 1 |

《百年孤独》已由当前用户买过。《追风筝的人》只有三度好友 finn 买过。这两本书都不在结果中。

演示用到的账号如下。

| 用途 | 账号 | 密码 |
| --- | --- | --- |
| 书城网页 | `hw10demo` | `demo2026` |
| Neo4j Browser | `neo4j` | `bookstore10` |
| MySQL | `root` | 见 `application.properties`，当前为 `123` |
| MongoDB、Redis、Kafka | 无 | 不需要密码 |

---

# 第一部分　全流程运行命令

## 0. 环境与工程位置

```bash
cd /Users/zhuolifeng/work_dir/Web
docker version
docker compose version
mvn -v
mysql --version
node -v
python3 --version
lsof -nP -iTCP:3000 -iTCP:3306 -iTCP:7687 -iTCP:8080 -sTCP:LISTEN
```

本机使用 Spring Boot 3.2.5、Java 17 编译目标、Maven、MySQL 8、React 18 和 Docker Desktop。Neo4j Community 5.26.35 运行在容器内。若 Docker 或 MySQL 尚未启动，分别执行 `docker desktop start` 和 `brew services start mysql`。

| 端口 | 用途 | 是否直接参与推荐 |
| --- | --- | --- |
| 7474 | Neo4j Browser 网页 | 可视化、手动查询 |
| 7687 | Bolt | Spring Data Neo4j 访问图数据库 |
| 3306 | MySQL | 登录、书目、已付款订单 |
| 8080 | Spring Boot | JWT 鉴权、推荐和详情 API |
| 3000 | React | 书城界面 |
| 6379、9092 | Redis、Kafka | 延续作业 7 的详情缓存和作业 5 的订单服务 |
| 27017 | MongoDB | 不参与推荐，详情页的作业 9 评价区使用 |

如果已有旧版后端占用 8080，先确认是哪个进程，避免把请求发给未包含推荐接口的版本。前端 HTTP 客户端默认使用 `http://localhost:8080/api/v1`。

## 1A. 一键部署 Neo4j 和导入图谱

```bash
bash hw10-neo4j/scripts/run_all.sh
docker compose -f hw10-neo4j/docker-compose.yml ps
```

脚本从自己的目录执行，等待健康检查成功后，先运行 [01_init.cypher](../hw10-neo4j/scripts/01_init.cypher)，再运行 [02_check.cypher](../hw10-neo4j/scripts/02_check.cypher)。预期有两条唯一约束、6 个 User、6 个 Book、6 条 FRIEND_OF、13 条 PURCHASED。再次运行，数量不变，这就是「无重复数据」最直接的证明。脚本会把检查结果重新写入 [graph-check.txt](../hw10-neo4j/evidence/graph-check.txt)。

容器只对本机开放。默认用户名为 `neo4j`，本地实验密码为 `bookstore10`。若要自定义，在首次建卷前设置环境变量 `NEO4J_PASSWORD`，启动后端的终端也要设置相同值。已有数据卷会保留此前设置的密码。

## 1B. 分步执行和截图

也可以逐步执行下面的命令，使用默认演示密码。

```bash
cd hw10-neo4j
docker compose up -d --wait
docker compose exec -T neo4j cypher-shell -u neo4j -p bookstore10 < scripts/01_init.cypher
docker compose exec -T neo4j cypher-shell -u neo4j -p bookstore10 < scripts/02_check.cypher
cd ..
```

访问 [Neo4j Browser](http://localhost:7474/browser/)，连接本机 `localhost:7687`，输入上面的图数据库账号。下面每个代码块在 Browser 中单独运行。点击 Run，切到 Graph，使用全屏和 Zoom to fit 查看。

**全图**

```cypher
MATCH p = (:User)-[:FRIEND_OF|PURCHASED]->() RETURN p;
```

右侧应有 12 个节点和 19 条关系。图中 User 节点显示用户名，Book 节点显示书名。如显示内部 ID，在 Styling 中为 User 和 Book 分别选择 `username` 与 `title` 作为文字标签。

**只看为什么推荐《三体》**

```cypher
MATCH p = (:User {username:'hw10demo'})-[:FRIEND_OF*1..2]-(:User)-[:PURCHASED]->(:Book {bookId:4})
RETURN p;
```

可以用鼠标拖开重叠节点。右侧可见 5 个用户节点，其中包括当前用户，另有 1 个图书节点。这里只有 4 条购买边，底部却显示 5 条路径。切到表格视图能看到不同路径。

**验证好友距离和路径数**

```cypher
MATCH p = (me:User {username:'hw10demo'})-[:FRIEND_OF*1..2]-(f:User)
RETURN f.username AS name, count(p) AS paths, min(length(p)) AS distance
ORDER BY distance, name;
```

| name | paths | distance |
| --- | ---: | ---: |
| bob | 1 | 1 |
| chen | 1 | 1 |
| dana | 2 | 2 |
| eva | 1 | 2 |

从 hw10demo 经 bob 能找到 dana，经 chen 也能找到 dana。到达同一个人有两条路径。实际统计的是不同购买者，所以 dana 每本书只贡献 1。

**直接在 Browser 中得到推荐结果**

```cypher
MATCH (me:User {username:'hw10demo'})-[:FRIEND_OF*1..2]-(f:User)
WHERE f <> me
WITH DISTINCT me, f
MATCH (f)-[:PURCHASED]->(b:Book)
WHERE NOT (me)-[:PURCHASED]->(b)
RETURN b.bookId AS bookId, b.title AS title, count(DISTINCT f) AS friendCount
ORDER BY friendCount DESC, bookId ASC;
```

`RETURN` 中必须包含 `bookId`，才能用它排序。`RETURN` 使用聚合函数后，`ORDER BY` 只能使用已返回的内容。写成 `ORDER BY friendCount DESC, b.bookId` 而不返回书号，会报 `SyntaxError`。

**证明唯一约束生效**

```bash
docker compose -f hw10-neo4j/docker-compose.yml exec neo4j \
  cypher-shell -u neo4j -p bookstore10 'CREATE (:User {username:"bob"});'
```

这条命令**应当报错**，提示 `username = 'bob'` 的节点已存在。数据不会写入，User 仍为 6 个。

## 2. 启动书城后端

**终端 A**。本次演示使用独立 MySQL 库 `bookstore_hw10`。原工程启动时会执行 `schema.sql` 和 `data.sql`，初始化书目和管理员。单独指定 Kafka 主题与消费组，让演示订单和原工程订单相互隔离。

```bash
cd /Users/zhuolifeng/work_dir/Web
docker compose -f backend/redis/docker-compose.yml up -d
docker compose -f backend/kafka/docker-compose.yml up -d
docker start hw9-mongodb-mongo-1   # 详情页评价区使用，不影响推荐
mysql -uroot -p -e 'CREATE DATABASE IF NOT EXISTS bookstore_hw10 CHARACTER SET utf8mb4;'
mvn -f backend/pom.xml test
mvn -f backend/pom.xml -DskipTests package
java -jar backend/target/bookstore-backend-0.0.1-SNAPSHOT.jar \
  '--spring.datasource.url=jdbc:mysql://localhost:3306/bookstore_hw10?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai' \
  --bookstore.kafka.order-topic=hw10-test-orders \
  --bookstore.kafka.consumer-group=hw10-test
```

出现 `Enter password:` 时要输入的是 MySQL 密码，`docker start` 不需要密码。输入时屏幕不显示字符。

如果 jar 已是最新，可跳过两条 `mvn` 命令。

MySQL 账号沿用 `backend/src/main/resources/application.properties`。如果本机凭据不同，可在启动前设置 `SPRING_DATASOURCE_USERNAME` 和 `SPRING_DATASOURCE_PASSWORD`。看到 `Started BookstoreApplication` 后，保持终端 A 运行。

**终端 B**。核对 MySQL 中实际存在的图书。

```bash
cd /Users/zhuolifeng/work_dir/Web
mysql -uroot -p --default-character-set=utf8mb4 bookstore_hw10 \
  -e 'SELECT id,title FROM books WHERE id IN (1,3,4,6,7,8) ORDER BY id;'
```

启动命令如果漏掉 `--spring.datasource.url`，会连接原来的 `bookstore` 库。两个库的用户和订单相互独立，使用时请注意当前环境。

## 3. 注册演示用户并验证 API

```bash
python3 hw10-neo4j/scripts/verify_api.py --register
```

这一步在书城 MySQL 中注册普通用户 `hw10demo`，默认演示密码为 `demo2026`。演示账号只用于本地测试。图里的同名节点已在初始化时创建，不能直接用图数据库账号登录书城。

第一次注册返回 201，已存在时返回 409，脚本会继续尝试登录。已经注册后可直接运行下列命令。

```bash
python3 hw10-neo4j/scripts/verify_api.py
```

[验证脚本](../hw10-neo4j/scripts/verify_api.py) 会检查匿名请求、登录、列表排名、客户端额外传入用户名是否影响身份，以及第一本书的详情。它不会在报告中打印 JWT。最后看到 `PASS` 即通过。脚本预期使用初始图和没有真实已付订单的演示账号。

### 手动调用，适合展示 HTTP 返回值

```bash
BASE=http://localhost:8080/api/v1
curl -i "$BASE/recommend/books"
TOKEN=$(curl -fsS "$BASE/users/login" \
  -H 'Content-Type: application/json' \
  -d '{"username":"hw10demo","password":"demo2026"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["token"])')
curl -fsS -H "Authorization: Bearer $TOKEN" "$BASE/recommend/books" | python3 -m json.tool --no-ensure-ascii
unset TOKEN
```

第一次应返回 401。第二次返回 HTTP 200，外层是工程现有的 `ApiResponse`，`data` 是数组。第一个元素如下。

```json
{
  "bookId": 4,
  "title": "三体（全集）",
  "author": "刘慈欣",
  "coverImg": "/images/three-body.jpg",
  "category": "科幻小说",
  "friendCount": 4
}
```

## 4. 启动前端和演示跳转

在终端 B 继续操作。

```bash
cd /Users/zhuolifeng/work_dir/Web/frontend
# 首次安装依赖时执行，当前工程已有 node_modules 可以跳过
npm ci
npm start
```

1. 打开 [推荐页](http://localhost:3000/recommendations)。未登录会跳转到登录页。
2. 用 `hw10demo` 和 `demo2026` 登录，会回到推荐页。也可从首页点击左侧「好友在读」。
3. 从左到右核对 4、3、2、1 位好友。打开开发者工具的 Network 面板，查看 `recommend/books` 响应。
4. 点击《三体（全集）》任意位置。地址变为 `/book/4`，页面显示刘慈欣、评分、价格和购买入口。
5. 浏览器后退，回到书单。若换成一个在图中没有好友的新账号，页面会显示空状态和首页链接。

[书城实拍](../hw10-neo4j/evidence/02-recommendations.png) 与 [详情页实拍](../hw10-neo4j/evidence/03-detail.png) 可以在无法现场启动时用于说明。

### 演示时注意　买过的书会从推荐中消失

用 `hw10demo` 下单购买推荐的书后，刷新推荐页，这本书就会消失。这是正确行为，因为作业要求只推荐尚未购买的书。书城下单时直接将状态设为 `PAID`，随后被 MySQL 的已购过滤排除。

`verify_api.py` 固定核对初始的四本书，此时也会失败，并不代表接口出错。建议**先运行验证脚本，再演示购买**。演示后可用下面的命令恢复。

```bash
mysql -uroot -p bookstore_hw10 -e "UPDATE orders o JOIN users u ON o.user_id = u.id SET o.status='CANCELLED' WHERE u.username='hw10demo' AND o.status='PAID';"
```

它只修改演示库 `bookstore_hw10` 中该账号的订单。

## 5. 回归验证、打包和停止

```bash
cd /Users/zhuolifeng/work_dir/Web
mvn -f backend/pom.xml -Dtest=RecommendationServiceTest test
(cd frontend && CI=true npm test -- --watchAll=false --runInBand)
(cd frontend && npm run build)
unzip -t hw10-submission.zip
unzip -l hw10-submission.zip
```

完成作业 10 时，完整 Maven 测试 42 项通过，前端 6 套共 35 项通过，生产构建成功。其中作业 10 自己的测试是后端 3 项、前端 2 项。之后加入了其他作业的代码，现在运行时总数会不同。

作业 10 只上传 `hw10-submission.zip`，共 28 个文件，约 1 MB。

**不要重新打包作业 10。** 现有 ZIP 保存的是作业 10 完成时的版本。工作区的 `App.js` 等文件后来加入了作业 9 和 11 的代码，现在运行 `package_hw9_hw10.py 10`，包内的 `App.js` 会引用没有收录的 `SemanticSearchPage`。不带参数运行该脚本也会覆盖作业 10 的 ZIP。

结束时在前后端各自的终端按 Ctrl+C。以下命令停止图数据库并保留数据卷。不要使用 `down -v`，它会删除图数据。Redis 和 Kafka 如有其他项目在用可继续保留。

```bash
docker compose -f hw10-neo4j/docker-compose.yml stop
```

## 6. 常见报错

| 现象 | 优先检查 |
| --- | --- |
| Browser 能打开，后端仍连不上 | 7474 是网页端口。检查 `docker compose -f hw10-neo4j/docker-compose.yml ps` 和 Bolt 的 7687 |
| Neo4j 密码错误 | 确认已有卷首次初始化时的密码，检查后端和脚本的 `NEO4J_PASSWORD` 是否一致 |
| 登录成功但列表为空 | 登录名必须与图中 `username` 一致。检查是否为 `hw10demo`、初始关系是否导入、MySQL 书目是否齐全 |
| 账号存在却登录失败 | 确认后端连接的 MySQL 库。已有账号的密码不会因 `--register` 改变，可用 `HW10_DEMO_PASSWORD` 指定脚本登录密码 |
| `GET` 返回 401 | 用书城账号重新登录，检查请求头中有 Bearer 令牌 |
| `GET` 返回 503 | Neo4j 停止或连接异常时会显示重试按钮。图服务恢复后点重试 |
| Browser 报 `it is not possible to access variables declared before the WITH/RETURN` | 聚合后用了没有返回的变量排序。先返回 `b.bookId AS bookId`，再写 `ORDER BY friendCount DESC, bookId ASC` |
| MySQL 提示 `Access denied` | 本机 root 密码与项目配置不同，启动后端时在末尾加 `--spring.datasource.password=你的密码` |
| 详情正常但评价区加载失败 | MongoDB 未启动，执行 `docker start hw9-mongodb-mongo-1` |
| API 排名少一本 | 检查当前用户在 `orders` 中是否有 `PAID` 订单，也要检查该书是否已从 `books` 删除 |
| 详情页短时间多次访问返回 429 | 作业 7 的 Sentinel 规则仍生效，稍等后再点击 |

---

# 第二部分　作业要求与 5 个评分点

## 2.0 四步如何衔接

| 步骤 | 做什么 | 得到什么 |
| --- | --- | --- |
| 1　Neo4j | 部署图数据库，建约束，导入好友与购书关系 | 可以在 Browser 中手动查询的图 |
| 2　Spring Data Neo4j | 用 Bolt 连接，把图映射成 Java 类型 | 后端能够访问图 |
| 3　查询与 API | 编写多跳 Cypher，补齐书目信息 | 返回推荐列表的 REST 接口 |
| 4　前端 | 调用接口并生成书卡 | 用户能查看并点击的页面 |

**完整调用链**

```text
Layout.js                   点击「好友在读」
  → App.js                  匹配 /recommendations
  → RequireAuth.js          检查登录
  → RecommendationsPage.js  useEffect 发起请求
  → bookService.js          recommendations()
  → http.js                 加地址前缀和 JWT
  → GET /api/v1/recommend/books
  → RecommendationController.recommend()
  → RecommendationService.forUser()
      ├→ RecommendationRepository.recommend()   Neo4j，推荐哪些书、几位好友买过
      └→ BookRepository.findUnpurchased()       MySQL，书目信息、排除已付款的书
  → 返回 JSON，页面生成书卡
```

**改动了哪些文件**

| 位置 | 新增 | 修改 |
| --- | --- | --- |
| 后端 | `recommendation/` 包中的 6 个类、`recommendations.properties`、`RecommendationServiceTest.java` | `pom.xml` 增加依赖，`BookRepository.java` 增加 `findUnpurchased` |
| 前端 | `RecommendationsPage.js`、`RecommendationsPage.css`、`RecommendationsPage.test.js` | `App.js` 增加路由，`Layout.js` 增加菜单，`bookService.js` 增加接口调用 |
| Neo4j | `hw10-neo4j/` 整个目录 | 无 |

5 个修改过的原有文件都只增加了代码，没有改动原有逻辑。同一次 Git 提交还包含作业 11，其中 `SecurityConfig.java` 和名称含 `semantic` 的改动都属于作业 11。

## 2.1 部署、约束和 MERGE　1 分

**Neo4j 是什么？** 它是图数据库。MySQL 用表和行保存数据，Neo4j 用节点和关系保存数据。查询「好友的好友买过什么」时，MySQL 需要多次 JOIN，Neo4j 沿着关系走即可。Cypher 是它的查询语言，地位相当于 MySQL 的 SQL。

这一步没有修改书城原有的 Java 或前端代码，全部是 `hw10-neo4j/` 下的新文件。

[部署文件](../hw10-neo4j/docker-compose.yml) 只启动一个 Neo4j Community 实例，数据保存在命名卷中，重建容器后仍在。[初始化文件](../hw10-neo4j/scripts/01_init.cypher) 中有两类节点和两类关系。

| 图元素 | 业务含义 | 例子 |
| --- | --- | --- |
| `(:User)` | 用登录名定位一个人 | `{username:'hw10demo'}` |
| `(:Book)` | 书号与 MySQL 主键对应 | `{bookId:4,title:'三体（全集）'}` |
| `-[:FRIEND_OF]-` | 两个用户互为好友 | hw10demo 与 bob |
| `-[:PURCHASED]->` | 从用户指向买过的书 | bob 买了 4 号书 |

```cypher
CREATE CONSTRAINT unique_username IF NOT EXISTS
FOR (u:User) REQUIRE u.username IS UNIQUE;

CREATE CONSTRAINT unique_book_id IF NOT EXISTS
FOR (b:Book) REQUIRE b.bookId IS UNIQUE;
```

再看图书初始化的核心写法。

```cypher
UNWIND [[4,'三体（全集）'], [6,'小王子']] AS row
MERGE (b:Book {bookId: row[0]})
SET b.title = row[1];
```

`UNWIND` 将列表变成多行。`MERGE` 用稳定的书号找节点，找不到再创建。`SET` 更新可能变化的标题。若把书名也放进匹配键，改名后整个模式将匹配失败，可能触发书号唯一约束。

`MERGE` 表示有就匹配、没有才创建，而 `CREATE` 每次都会新建。约束和 `MERGE` 分工不同。约束保证节点不重复，还会自动建立索引。`MERGE` 让脚本可以反复执行，关系没有设置约束，去重依靠 `MERGE`。

关系也先 `MATCH` 两端已有节点，再 `MERGE` 两端之间的边。好友关系只建一条，查询时可双向遍历。购买关系从用户指向书，方向具有业务含义。

```text
hw10demo ── bob ─── dana
    └────── chen ── dana
              └──── eva ── finn
```

### 一张表读懂测试数据

| 用户 | 距 hw10demo 的最短距离 | 图中购买书号 | 用途 |
| --- | ---: | --- | --- |
| hw10demo | 0 | 1 | 当前用户已购过滤 |
| bob | 1 | 1、4、3 | 和当前用户共同买过 1 号书 |
| chen | 1 | 4、3、6 | 存储的好友边指向当前用户，验证无向查询 |
| dana | 2 | 4、3、6 | 能经 bob 和 chen 到达，验证去重 |
| eva | 2 | 4、7 | 只查一度就会漏掉 7 号书 |
| finn | 3 | 8 | 验证查询最多走两跳 |

> **答辩时可以这样说**　我用 Docker Compose 部署了单机版 Neo4j。图中有 User 和 Book 两类节点，FRIEND_OF 和 PURCHASED 两类关系，书号和书名与书城的初始数据一致。我给 username 和 bookId 建了唯一约束，再用 MERGE 录入数据，所以脚本重复执行也不会产生重复。

## 2.2 Spring Data Neo4j 集成　1 分

第一步把图存进了 Neo4j，这一步让书城后端能够连接并读取它。Spring Data Neo4j（SDN）对于 Neo4j，相当于 Spring Data JPA 对于 MySQL，负责连接、对象映射，并自动生成仓储实现。

后端 Java 路径以 `backend/src/main/java/com/bookstore/` 为起点。

| 文件 | 实现内容 |
| --- | --- |
| [pom.xml](../backend/pom.xml) | 引入 `spring-boot-starter-data-neo4j`，版本由 Spring Boot 管理 |
| [recommendations.properties](../backend/src/main/resources/recommendations.properties) | Bolt 地址、账号密码、连接和获取连接的超时 |
| [GraphConfig.java](../backend/src/main/java/com/bookstore/recommendation/GraphConfig.java) | `@PropertySource` 加载配置，`@EnableNeo4jRepositories` 指定图仓储及事务管理器 |
| [GraphUser.java](../backend/src/main/java/com/bookstore/recommendation/GraphUser.java) | `@Node("User")`、`@Id String username`、两种 `@Relationship` |
| [GraphBook.java](../backend/src/main/java/com/bookstore/recommendation/GraphBook.java) | `@Node("Book")`、`@Id Long bookId` 和书名 |
| [RecommendationRepository.java](../backend/src/main/java/com/bookstore/recommendation/RecommendationRepository.java) | 继承 `Neo4jRepository<GraphBook, Long>`，返回书号和好友数 |

`@Node` 指定 Neo4j 标签，`@Id` 标识业务主键，`@Relationship` 描述关联。图实体与已有 JPA 实体各自映射自己的数据库。推荐中的双向好友遍历由自定义 Cypher 显式指定。

| 第一步的图 | 这一步的 Java | 注解 |
| --- | --- | --- |
| `:User`、`:Book` 标签 | `GraphUser`、`GraphBook` | `@Node` |
| `username`、`bookId` | 实体主键 | `@Id` |
| `FRIEND_OF` | `friends` 列表 | `@Relationship` |
| `PURCHASED` | `purchases` 列表 | `@Relationship` |

配置中的 `${NEO4J_URI:bolt://localhost:7687}` 表示优先读取环境变量，没有设置时使用冒号后的默认值。Bolt 是 Neo4j 供程序使用的二进制协议。仓储是接口，没有手写实现类，Spring 启动时会自动生成。

### 为什么要单独配置事务？

原书城的注册、购物车、订单依赖 JPA 和 `@Transactional`。`GraphConfig` 将 `JpaTransactionManager` 设为默认的 `@Primary`，并指定图仓储使用 `neo4jTransactionManager`。因此原订单逻辑继续写 MySQL。两次读取独立进行，没有假定 MySQL 与 Neo4j 共享一个事务。

> **答辩时可以这样说**　我引入 Spring Data Neo4j，用 Bolt 连接数据库，用 @Node、@Id、@Relationship 把节点和关系映射成 Java 实体，再创建继承 Neo4jRepository 的接口。书城同时使用 MySQL 和 Neo4j，所以我把两者的事务管理器分开，不影响原有订单功能。

## 2.3 参数化多跳查询和 REST API　1 分

**Repository 中的核心查询**

位于 [RecommendationRepository.java](../backend/src/main/java/com/bookstore/recommendation/RecommendationRepository.java)，写在 `@Query` 注解里。输入用户名，返回书号和好友购买人数。

```cypher
MATCH (me:User {username: $username})-[:FRIEND_OF*1..2]-(f:User)
WHERE f <> me
WITH DISTINCT me, f
MATCH (f)-[:PURCHASED]->(b:Book)
WHERE NOT (me)-[:PURCHASED]->(b)
RETURN b.bookId AS bookId, count(DISTINCT f) AS friendCount
ORDER BY friendCount DESC, bookId ASC
```

要在 Browser 手动执行，先单独执行 `:param username => 'hw10demo'`。也可以使用脚本 `02_check.cypher` 的最后一条语句，它额外返回书名和购买者，方便核对。

| 步骤 | 在样本上发生了什么 |
| --- | --- |
| `$username` | Java 方法的 `@Param("username")` 绑定当前登录名 |
| `*1..2` | 得到 5 条好友路径，排除三度的 finn |
| `WHERE f <> me` | 避免把绕回当前用户的路径当成好友 |
| `WITH DISTINCT me, f` | 相同好友合并，得到 bob、chen、dana、eva |
| `MATCH ... PURCHASED` | 四位好友分别有 3、3、3、2 条购买关系，共 11 条 |
| `WHERE NOT` | 剔除 bob 购买的 1 号书，剩下 10 条 |
| `count(DISTINCT f)` | 按返回的书号分组，得到 4 + 3 + 2 + 1 = 10 |
| `ORDER BY` | 人数多的排在前面，同分时按书号排序，保证结果稳定 |

**从请求到返回值**

1. 现有 `JwtAuthenticationFilter` 验证令牌，将用户名写入认证主体，将用户 ID 放入请求属性。`SecurityConfig` 默认要求该接口完成认证。
2. [RecommendationController](../backend/src/main/java/com/bookstore/recommendation/RecommendationController.java) 读取 `principal.getName()` 和 `@RequestAttribute Long userId`，交给服务。浏览器即使附带 `?username=finn` 也不能切换到别人的推荐。
3. [RecommendationService](../backend/src/main/java/com/bookstore/recommendation/RecommendationService.java) 得到 `RankedBook(bookId, friendCount)`。空列表直接返回，不执行空的 `IN` 查询。
4. [BookRepository.findUnpurchased](../backend/src/main/java/com/bookstore/repository/BookRepository.java) 一次查询取回候选书。在 `orders` 与 `order_item` 中用 `NOT EXISTS` 排除当前用户已付款的书。已删除书目自然不会命中。
5. 数据库批量读取的返回顺序不保证等于推荐顺序。服务按书号建立映射，再遍历原图排名，补齐书名、作者、分类和封面。
6. Neo4j 不可用时，服务返回 503 和「好友推荐暂时不可用，请稍后重试」，不暴露驱动的内部错误。

**`forUser` 为什么要合并两个数据库？**

| 数据库 | 提供 | 缺少 |
| --- | --- | --- |
| Neo4j | 推荐哪些书、几位好友买过 | 作者、封面、分类、最新订单 |
| MySQL | 书目信息、真实订单 | 好友关系 |

`RecommendationService.forUser(username, userId)` 由 `RecommendationController` 调用，把两边的结果合并成最终列表。

**降序是怎么实现的？**

1. **Neo4j 负责排序。** 返回列中有 `bookId`，Cypher 会自动按书分组，相当于 SQL 的 `GROUP BY`。`count(DISTINCT f)` 统计每本书的好友人数，`ORDER BY friendCount DESC` 让人数多的排在前面。
2. **Service 负责保持顺序。** 它遍历有序的 `ranked`，MySQL 的结果只用来按书号查信息。
3. **前端不再排序。** 页面按接口返回的顺序显示。

[RecommendationServiceTest](../backend/src/test/java/com/bookstore/recommendation/RecommendationServiceTest.java) 模拟 MySQL 以相反顺序返回图书，验证最终结果仍保持图的排名。

**为什么图里和 MySQL 都要检查已购？**

图里有演示购买关系，MySQL 有书城新生成的真实订单。实测在独立库用 bob 登录，初始只推荐 6 号书《小王子》。通过原购物车下单后订单状态为 `PAID`，再次请求返回空列表。切回 hw10demo 仍有四本书，说明订单过滤限定了当前用户。

目前好友购买热度来自初始化的图数据。其他人在 MySQL 新下单不会自动增加图中的好友购买人数。要实时更新，可在订单提交成功后通过事件更新图中的购买关系。

> **答辩时可以这样说**　我在 Repository 里用 @Query 写了参数化 Cypher，用 FRIEND_OF*1..2 找一到二度好友，用 WHERE NOT 排除自己已购的书，再按不同好友的购买人数降序排列。Service 到 MySQL 批量补充书目信息，并保持图的排名。Controller 从 JWT 取得当前用户，通过 GET /api/v1/recommend/books 返回结果。

## 2.4 前端接入与详情跳转　1 分

作业允许在首页新增栏目或制作独立推荐页，这里采用独立推荐页 `/recommendations`。

| 文件 | 讲解时定位 |
| --- | --- |
| [Layout.js](../frontend/src/components/Layout.js) | 「好友在读」菜单、选中状态、跳转路径 |
| [App.js](../frontend/src/App.js) | `/recommendations` 由 `RequireAuth` 保护，未登录时保留原路径 |
| [bookService.js](../frontend/src/services/bookService.js) | `http.get('/recommend/books')`，已有 HTTP 客户端统一加前缀和 JWT |
| [RecommendationsPage.js](../frontend/src/pages/RecommendationsPage.js) | `useEffect` 拉取推荐，读取 `res.data`，按返回顺序生成书卡 |
| [RecommendationsPage.css](../frontend/src/pages/RecommendationsPage.css) | 自适应网格、封面、标题、好友购买数与详情入口 |

前端不传用户名。[http.js](../frontend/src/services/http.js) 从 `localStorage` 取出令牌放入请求头，后端由此识别用户。收到 401 时，它会清除登录信息并跳转到登录页。

**点击一本书之后**

```text
RecommendationsPage.js   <Link to="/book/4">
  → App.js               匹配 book/:id
  → BookDetailPage.js    useParams() 取得 id
  → bookService.getById  GET /api/v1/book/4，显示详情
```

每张书卡的 `Link` 都指向已有的 `/book/` 加书号。能准确跳转，是因为图中的 `bookId` 与 MySQL 主键一致。`Link` 只切换页面组件，不刷新整个网页。这一步可展示作业 7 的缓存和现有详情模块仍能一起工作。

| 页面状态 | 显示内容 |
| --- | --- |
| 加载中 | 转圈 |
| 失败 | 错误提示和「重试」按钮，点击后重新请求 |
| 无结果 | 「暂时没有新的好友推荐」和首页链接 |
| 成功 | 书卡，包含封面、书名、作者、分类和「N 位好友买过」 |

`useEffect` 中的 `active` 标记用于防止用户离开页面后，迟到的响应还去更新状态。

实测停止本实验的图容器后，登录仍成功，推荐接口返回 503。重新启动图容器后，接口恢复 200。

> **答辩时可以这样说**　我新增了独立的「好友在读」页面，从侧边栏进入，并要求登录。页面打开时调用推荐接口，令牌由统一的 HTTP 客户端自动携带。返回的书单渲染成卡片，每张卡片用 Link 指向原有的详情页。图里的书号与 MySQL 一致，所以能准确跳转。

## 2.5 提交材料和运行效果　1 分

| 材料 | 证明内容 |
| --- | --- |
| [全图](../hw10-neo4j/evidence/01-neo4j-browser.png) | Neo4j Browser、两种节点和两种关系及总数 |
| [首本书的路径](../hw10-neo4j/evidence/01b-three-body-paths.png) | 五条路径到达四个不同的购买者 |
| [推荐列表](../hw10-neo4j/evidence/02-recommendations.png) | 实际登录账号、书名、好友购买人数和排序 |
| [详情页](../hw10-neo4j/evidence/03-detail.png) | 点击推荐书后的书城详情 |
| [图查询输出](../hw10-neo4j/evidence/graph-check.txt) | 约束和计数、各书的购买者名单 |
| [接口输出](../hw10-neo4j/evidence/api-check.txt) | 401、200、JSON 字段、排序和详情校验 |

作业包内保留了 [提交说明](../hw10-neo4j/HW10_NEO4J.md)、脚本、后端与前端核心源码及测试。按题意排除整个工程、Jar、构建产物、依赖目录、数据库数据卷和个人配置。图脚本可独立演示，运行书城仍需原项目。

### 两分钟答辩顺序

1. 在推荐页指出第一本书显示 4 位好友买过，点击打开详情。
2. 回到 Neo4j Browser，展示全图及只看 4 号书的路径，指出 dana 有两条到达路径。
3. 打开 Repository，指出 1 至 2 跳、去重、已购过滤和排序。说明 1 号、8 号书各自被排除的原因。
4. 打开 Controller 和页面代码，说明服务端如何识别用户、如何用同一书号关联 MySQL、如何跳转详情。
5. 展示运行记录和提交清单。

### 按评分点逐项演示时打开什么

| 评分点 | 打开的文件 | 展示的运行效果 |
| --- | --- | --- |
| 1　Neo4j | `docker-compose.yml`、`01_init.cypher` | 连续运行两次 `run_all.sh`，数量不变；Browser 全图 |
| 2　SDN | `pom.xml`、`recommendations.properties`、`GraphUser.java`、`GraphBook.java`、`GraphConfig.java` | 后端正常启动，推荐接口能返回图中的数据 |
| 3　查询与 API | `RecommendationRepository.java`、`RecommendationService.java`、`RecommendationController.java` | `verify_api.py` 最后一行为 `PASS` |
| 4　前端 | `RecommendationsPage.js`、`App.js`、`Layout.js`、`bookService.js` | 推荐页显示 4、3、2、1，点击《三体》进入 `/book/4` |
| 5　材料 | `HW10_NEO4J.md`、`evidence/` | `unzip -l hw10-submission.zip` |

时间紧时只展示三样：`RecommendationRepository.java`、`verify_api.py` 的 `PASS`，以及网页点击跳转。

---

# 第三部分　延伸问答

## Q1　什么是一度、二度好友？

一度好友和当前用户之间有一条好友边。二度好友要经一位中间好友到达。最后从好友到图书的购买边不计入社交距离，因此二度好友买书的完整路径有三条边。

## Q2　为什么好友关系两端都不写箭头？

一对好友只存一条边。样本中 chen 指向 hw10demo，hw10demo 指向 bob。如果只沿出边找，就会漏掉 chen。无向匹配能读取两种方向。购买关系需要明确谁买了哪本书，使用有向匹配。

## Q3　为什么不用普通的 `count(*)`？

直接对原始路径计数会把经两条路径找到的 dana 算两次。先对好友去重可避免重复沿着购买边遍历，最终用 `count(DISTINCT f)` 明确人数口径，即使同一用户对一本书有多条购买记录也只计一次。

## Q4　Neo4j 的节点 ID 为什么不能直接用于详情页？

书城路由使用 MySQL 主键。Neo4j 的内部标识属于图数据库，两个系统的编号没有天然对应关系。用 `Book.bookId` 存储书城主键，查询和跳转才能稳定对应。

## Q5　为什么接口没有 username 参数？

推荐属于当前登录用户。JWT 已提供认证后的用户名和用户 ID。用户名用于图中定位，用户 ID 过滤 MySQL 订单。浏览器只需带令牌，不能自行决定查询其他人的书单。

## Q6　为什么不在前端给每张卡再发一个详情请求？

推荐结果可能很多，每张卡单独调用会造成额外网络开销，也容易触发详情限流。服务端批量读取候选书目，页面一次即可拿到展示字段，真正点击时再加载完整详情。

## Q7　Neo4j 和 MySQL 各自负责什么？

Neo4j 表达好友关系和购买关联，擅长沿关系查找候选人。MySQL 继续负责登录、书籍详情、库存、订单和付款状态。两边使用共同的业务标识。这样保留了原订单流程，又能单独演示图遍历。

## Q8　如何证明导入没有重复？

脚本重跑前后都检查 `SHOW CONSTRAINTS`、节点数和关系数。单独检查重复购买边可运行以下查询，初始数据应返回零行。

```cypher
MATCH (u:User)-[r:PURCHASED]->(b:Book)
WITH u.username AS name, b.bookId AS bookId, count(r) AS n
WHERE n > 1
RETURN name, bookId, n;
```

## Q9　图越来越大时怎么优化？

从带唯一约束的用户名定位起点，把跳数限制为 1 至 2，尽早对好友去重。可用 `PROFILE` 观察实际扩展行数。若要加分页，注意 MySQL 还会过滤已买或不存在的书，过早截断候选集可能导致页面缺项。

## Q10　如果要把新订单实时反映到好友列表呢？

在 MySQL 订单事务提交后发布成功事件，复用已有 Kafka 基础设施。消费端按用户名和书号 `MERGE` 购买关系，让重复投递不会重复加分。如果以后要统计购买次数或退款，还需要保存订单号并定义取消订单如何处理。本次作业的热度按不同好友人数计算。

## Q11　`GraphUser` 在哪里用到？

它完成了用户节点和两种关系的建模。推荐查询直接用 Cypher 遍历，没有通过 `GraphUser.friends` 读取，这样一次查询就能得到结果，不必把好友网络加载到 Java 中。另外，`@Relationship` 默认只表示出边，而好友查询需要忽略方向，所以由 Cypher 明确写出。

## Q12　`@Id` 会自动创建唯一约束吗？

不会。它只告诉 SDN 哪个字段是主键。真正的约束由 `01_init.cypher` 创建。

## Q13　已经有 `WITH DISTINCT`，为什么还要 `count(DISTINCT f)`？

`WITH DISTINCT` 先合并经多条路径到达的同一好友，当前数据下已经足够。`count(DISTINCT f)` 是额外保障，即使以后出现重复的购买关系，每位好友仍只计一次。

## Q14　为什么要写 `f <> me`？

它明确排除当前用户。Cypher 不会在一条路径中重复走同一条关系，每对好友又只有一条边，所以两跳以内不会绕回自己。写上这个条件，以后扩大跳数或出现重复好友边时仍然正确。

## Q15　接口路径为什么是 `/api/v1/recommend/books`？

书城的接口统一使用 `/api/v1` 前缀，推荐接口沿用同样的规则。作业中的 `/api/recommend/books` 前面写了「如」，属于示例。
