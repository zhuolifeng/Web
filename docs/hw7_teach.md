# 作业 7 讲解：Redis 缓存治理 + Sentinel 限流熔断

> 代码目录：`backend/`（下文路径均相对于 `backend/`）
> Java 包前缀省略：`src/main/java/com/bookstore/` 记为 `…/`
>
> 结构：**第一部分** 全流程运行命令 → **第二部分** 作业要求与 5 个评分点的实现 → **第三部分** 延伸问答（原理补充）

---

# 第一部分：全流程运行命令

所有命令都在 `backend/` 目录下执行。环境：JDK 17+、Maven、MySQL 8.4（Homebrew，账号 `root/123`）、Docker（运行 Redis）。

> 本机**没有安装** `redis-cli` 和 `jmeter`：`redis-cli` 统一通过 `docker exec bookstore-redis redis-cli` 调用；JMeter 需要先 `brew install jmeter`。

## 0. 前置检查

```bash
cd /Users/zhuolifeng/work_dir/Web/backend

# MySQL：8.4.x，库 bookstore，图书表名是 books（不是 book）
brew services start mysql            # 已在运行可跳过
mysql -uroot -p123 -e "SELECT VERSION();" 2>/dev/null
mysql -uroot -p123 -e "select id,title from bookstore.books limit 3;" 2>/dev/null
# 预期：1 百年孤独 / 2 人类简史：从动物到上帝 / 3 活着

# 端口检查：8080（后端）、6379（Redis）、8719（Sentinel 命令端口）
lsof -i :8080 -i :6379 -i :8719
# 若 8080 已被一个旧的后端进程占用，先确认是不是自己的 java 进程，再决定是否停掉
```

## 1. 启动 Redis

```bash
docker compose -f redis/docker-compose.yml up -d
docker exec bookstore-redis redis-cli ping          # 预期：PONG
```

> 也可以 `brew install redis && brew services start redis`，二选一，都监听 `localhost:6379`。

## 2. 编译、单元测试、启动后端

```bash
# 单元测试（BookCacheRedisTest 会连真实 Redis；Redis 没启动时这 3 个测试自动跳过）
mvn test
# 只跑防击穿并发测试：
mvn -Dtest=BookCacheRedisTest test
# 预期输出：[防击穿] 并发线程=100, 全部拿到正确结果, 实际查库次数=1, 等锁线程数=99

# 打包并启动（另开一个终端，保持前台运行，方便看日志）
mvn -DskipTests package
java -jar target/bookstore-backend-0.0.1-SNAPSHOT.jar
# 启动日志中应看到：
#   [Sentinel] 已加载限流规则: resource=/api/v1/book/{id} QPS<=5
#   [Sentinel] 已加载熔断规则: resource=bookDetailQuery 异常比例>0.5 ...
```

## 3A. 一键验证（推荐）

```bash
./scripts/hw7_verify.sh                     # 输出同时保存到 hw7-evidence/verify-output.txt
python3 scripts/hw7_render_evidence.py      # 把输出渲染成 hw7-evidence/*.png
# 结尾应输出：全部检查通过
```

脚本依次验证：① Cache-Aside 读 ② 防穿透 ③ 写后删缓存 ④ 防击穿（JUnit + 真实 Redis）⑤ Sentinel 限流 429 ⑥ 对照组（无规则接口不受影响）。

## 3B. 手动逐步演示（讲解时用）

### ① Cache-Aside 读：首次查库并回写，再次命中缓存

```bash
# 管理员登录拿 token（缓存统计接口需要）
TOKEN=$(curl -s -X POST http://localhost:8080/api/v1/users/login \
  -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['data']['token'])")

# 清空缓存和统计
docker exec bookstore-redis redis-cli DEL bookstore:book:detail:1
curl -s -X DELETE http://localhost:8080/api/v1/admin/books/cache-stats -H "Authorization: Bearer $TOKEN"

# 请求两次
curl -s http://localhost:8080/api/v1/book/1 > /dev/null
curl -s http://localhost:8080/api/v1/book/1 > /dev/null

# 看 Redis 里的缓存和剩余 TTL
docker exec bookstore-redis redis-cli GET bookstore:book:detail:1
docker exec bookstore-redis redis-cli TTL bookstore:book:detail:1     # 1800~2100 之间

# 看统计：dbLoads=1（第一次查库），hits=1（第二次命中）
curl -s http://localhost:8080/api/v1/admin/books/cache-stats -H "Authorization: Bearer $TOKEN"
```

### ② 防缓存穿透：不存在的 id 只查一次库

```bash
curl -s -X DELETE http://localhost:8080/api/v1/admin/books/cache-stats -H "Authorization: Bearer $TOKEN"
docker exec bookstore-redis redis-cli DEL bookstore:book:detail:999999
for i in 1 2 3; do curl -s http://localhost:8080/api/v1/book/999999; echo; done   # 3 次都是 404

docker exec bookstore-redis redis-cli GET bookstore:book:detail:999999   # __NULL__
docker exec bookstore-redis redis-cli TTL bookstore:book:detail:999999   # ≤ 120
curl -s http://localhost:8080/api/v1/admin/books/cache-stats -H "Authorization: Bearer $TOKEN"
# misses=1, dbLoads=1, nullHits=2 → 3 次请求只查库 1 次

# 非法 id 直接 404，不访问 Redis
curl -s http://localhost:8080/api/v1/book/-1
```

### ③ Cache-Aside 写：更新数据库后删除缓存

```bash
curl -s http://localhost:8080/api/v1/book/1 > /dev/null                       # 确保缓存存在
docker exec bookstore-redis redis-cli EXISTS bookstore:book:detail:1          # 1

# 原样写回 id=1（PUT 需要管理员 token）
BODY=$(curl -s http://localhost:8080/api/v1/book/1 | python3 -c "import sys,json;print(json.dumps(json.load(sys.stdin)['data']))")
curl -s -X PUT http://localhost:8080/api/v1/admin/books/1 \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d "$BODY" > /dev/null

docker exec bookstore-redis redis-cli EXISTS bookstore:book:detail:1          # 0：提交后缓存已删
```

### ④ 防缓存击穿：100 线程并发只查库 1 次

```bash
mvn -Dtest=BookCacheRedisTest test
```

### ⑤ 查看 Sentinel 已加载的规则（第 4 分的补充证据）

```bash
curl -s "http://localhost:8719/getRules?type=flow"    | python3 -m json.tool   # resource=/api/v1/book/{id}, count=5.0, grade=1(QPS)
curl -s "http://localhost:8719/getRules?type=degrade" | python3 -m json.tool   # resource=bookDetailQuery, grade=1(异常比例), count=0.5
```

> 8719 被占用时 Sentinel 会自动顺延到 8720、8721…，以启动日志为准。

### ⑥ 限流 429：curl 并发

```bash
# 单个请求正常
curl -s http://localhost:8080/api/v1/book/1 | python3 -m json.tool | head -8

# 100 个请求、50 并发，统计状态码 → 约 5 个 200、95 个 429
seq 100 | xargs -P 50 -I{} curl -s -o /dev/null -w "%{http_code}\n" \
  http://localhost:8080/api/v1/book/1 | sort | uniq -c

# 看完整的 429 响应（先把这一秒的额度用完，紧接着发一个 -i 请求）
seq 20 | xargs -P 20 -I{} curl -s -o /dev/null http://localhost:8080/api/v1/book/1; \
curl -i http://localhost:8080/api/v1/book/1
# HTTP/1.1 429
# Retry-After: 1
# {"code":429,"message":"请求过于频繁，已被限流（Too Many Requests），请稍后重试","data":null}

# 对照组：没配规则的列表接口 → 30 个全是 200
seq 30 | xargs -P 10 -I{} curl -s -o /dev/null -w "%{http_code}\n" \
  http://localhost:8080/api/v1/books | sort | uniq -c
```

### ⑦ 限流 429：项目自带压测脚本（按秒统计）

```bash
# 匀速 20 req/s × 5s → 每秒稳定 5 个 200、15 个 429
python3 scripts/hw7_loadtest.py http://localhost:8080/api/v1/book/1 --rps 20 --duration 5 -c 20

# 突发 100 个请求、50 并发 → 5 个 200、95 个 429
python3 scripts/hw7_loadtest.py http://localhost:8080/api/v1/book/1 -n 100 -c 50
```

## 4. ⭐ JMeter 压测截图（第 5 分必需）

评分点要求的是 **JMeter / Postman / Apifox 的截图**，而现有的 `hw7-evidence/ratelimit-429.png` 是 Python 脚本输出渲染成的图片，建议补一张 JMeter 截图。

```bash
brew install jmeter

# GUI 模式（截图用）
jmeter -t jmeter/hw7-book-detail-ratelimit.jmx
```

压测计划已配置好：线程组“并发用户” 50 线程、Ramp-up 1 秒、循环 4 次，共 200 个请求，目标 `GET http://localhost:${PORT}/api/v1/book/${BOOK_ID}`（默认 localhost:8080、id=1）。

GUI 中的操作：

1. 点工具栏绿色 ▶ 运行。
2. 打开 **察看结果树**，点开一个红色请求：“取样器结果”显示 `Response code: 429`，“响应数据”显示 `{"code":429,...}` → **截图**。
3. 打开 **汇总报告**：Error % 约 95%（原因见第三部分 Q8）→ **截图**。
4. 重跑前点工具栏扫帚图标清空结果。

命令行模式（生成 HTML 报告，附加证据）：

```bash
rm -rf hw7-evidence/jmeter-report hw7-evidence/jmeter.jtl
jmeter -n -t jmeter/hw7-book-detail-ratelimit.jmx \
       -l hw7-evidence/jmeter.jtl -e -o hw7-evidence/jmeter-report

awk -F, 'NR>1{print $4}' hw7-evidence/jmeter.jtl | sort | uniq -c   # 只有 200 和 429 两种
open hw7-evidence/jmeter-report/index.html
```

**不装 JMeter 的替代方案：Postman / Apifox**
新建请求 `GET http://localhost:8080/api/v1/book/1` → 存入 Collection → Collection Runner 设置 Iterations=50、Delay=0ms → Run。单个请求只要几毫秒，顺序发送也远超 5 次/秒，结果列表会出现大量 `429 Too Many Requests`，截图即可。

## 5. 重新打包

```bash
cd /Users/zhuolifeng/work_dir/Web
# JMeter 截图存到 backend/hw7-evidence/，例如 jmeter-429-tree.png、jmeter-summary.png
zip -r hw7-submission.zip backend/hw7-evidence/jmeter-*.png backend/hw7-evidence/jmeter-report
unzip -l hw7-submission.zip | grep jmeter       # 确认已加入（zip -r 是追加，原有内容保留）
```

## 6. 停止

```bash
# 后端所在终端 Ctrl+C
docker compose -f backend/redis/docker-compose.yml down
```

## 7. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| `ERROR 1146: Table 'bookstore.book' doesn't exist` | 表名是 `books` |
| `mysql: [Warning] Using a password on the command line…` | 只是提示，加 `2>/dev/null` 隐藏 |
| `redis-cli: command not found` | 本机没装，用 `docker exec bookstore-redis redis-cli …` |
| `BookCacheRedisTest` 显示 Skipped | Redis 没启动（测试用 `assumeTrue` 自动跳过） |
| 一直全是 200、没有 429 | 发送速率不够（< 5 req/s），或请求的不是 `/api/v1/book/{id}` |
| 第 0 秒放行了 7 个而不是 5 个 | Sentinel 滑动窗口和压测脚本的“秒”没对齐，之后每秒稳定 5 个 |
| 8080 端口被占用 | 已有旧后端在运行，`lsof -i :8080` 确认后再处理 |

---

# 第二部分：作业要求与评分点实现

## 2.1 作业要求（作业7.docx）

> 背景：秒杀场景下，高并发访问会击穿缓存压垮数据库，同时需要对恶意请求进行限流。

| 要求 | 内容 |
|---|---|
| A | 在获取图书详情接口中引入 Redis 缓存（Cache-Aside 模式） |
| B | 缓存治理：防“缓存穿透”（缓存空对象或布隆过滤器）**或**防“缓存击穿”（setnx 分布式锁 / Redisson，只允许单线程查库重建缓存） |
| C | 限流熔断：引入 Sentinel 或 Spring Cloud Gateway，配置接口限流规则（例如每秒最多 5 个请求） |
| D | 压测并验证：超出限流阈值时返回 HTTP 429 或熔断降级信息 |

| 评分点（共 5 分） | 对应要求 |
|---|---|
| [1] 成功集成 Redis 并实现了数据的读写缓存分离 | A |
| [1] 成功实现了防穿透或防击穿的底层代码逻辑 | B |
| [1] 成功引入 Sentinel 或 Spring Cloud Gateway 等治理组件 | C |
| [1] 正确配置了针对该接口的限流/熔断规则 | C |
| [1] 提供并发压测工具（JMeter/Postman/Apifox）触发 429 限流响应的截图 | D |

## 2.2 整体架构：一次请求的完整流程

```
GET /api/v1/book/1
  │
  ▼
┌──────────────────────────────────────────┐
│ 第 1 层：Sentinel Web 资源 "/api/v1/book/{id}" │ ← SentinelWebInterceptor
│          限流规则 QPS ≤ 5                     │   超出 → SentinelBlockHandler → 429
└──────────────────────────────────────────┘
  │ 通过
  ▼
BookController.getOne()           （缓存对 Controller 透明，这一行没改）
  │
  ▼
┌──────────────────────────────────────────┐
│ 第 2 层：Sentinel 方法资源 "bookDetailQuery"   │ ← @SentinelResource
│          熔断规则 异常比例 > 50%              │   熔断中 → getByIdBlocked → 503
└──────────────────────────────────────────┘
  │ BookServiceImpl.getById()：id ≤ 0 直接 404
  ▼
BookCache.getOrLoad()
  ├─ GET bookstore:book:detail:1 命中 → 返回（"__NULL__" 也算命中，表示不存在）
  └─ 未命中 → SET lock NX EX 10 抢锁
              ├─ 抢到 → 双重检查 → findById 查 MySQL → SET 回写（查不到写 __NULL__）→ Lua 解锁
              └─ 没抢到 → sleep 50ms → 重读缓存 → 循环（最多 60 次，超时 503）

写操作（PUT/POST/DELETE 图书、下单扣库存）
  → 更新 MySQL → 事务提交后 DEL bookstore:book:detail:{id}
```

## 2.3 代码位置

| 文件 | 新增/修改 | 作用 |
|---|---|---|
| `pom.xml` | 修改 | 引入 `spring-boot-starter-data-redis`、`spring-cloud-starter-alibaba-sentinel` 及版本 BOM |
| `src/main/resources/application.properties` | 修改 | Redis 连接、缓存 TTL/锁参数、Sentinel 埋点与规则阈值 |
| `redis/docker-compose.yml` | 新增 | 本地单节点 Redis 7.2 |
| `…/cache/BookCache.java` | 新增 | Cache-Aside + 空对象 + 互斥锁 + TTL 抖动，全部 Redis 操作集中在这里 |
| `…/service/impl/BookServiceImpl.java` | 修改 | `getById` 走缓存 + `@SentinelResource`；写操作提交后删缓存 |
| `…/service/impl/OrderServiceImpl.java` | 修改 | 下单扣库存后删缓存 |
| `…/controller/BookController.java` | 修改 | 注入 `BookCache`，新增缓存统计接口（调试用） |
| `…/governance/SentinelRuleConfig.java` | 新增 | 启动时加载限流规则（QPS≤5）和熔断规则 |
| `…/governance/SentinelBlockHandler.java` | 新增 | 限流 → 429，熔断 → 503，统一 JSON 响应 |
| `src/test/…/cache/BookCacheRedisTest.java` | 新增 | 真实 Redis：Cache-Aside / 防穿透 / 100 线程防击穿 |
| `jmeter/hw7-book-detail-ratelimit.jmx` | 新增 | JMeter 压测计划（50 线程 × 4 次） |
| `scripts/hw7_loadtest.py` | 新增 | 并发压测，按秒统计 200/429 |
| `scripts/hw7_verify.sh` / `hw7_render_evidence.py` | 新增 | 一键验证 / 渲染截图 |
| `hw7-evidence/` | 新增 | 验证输出与截图 |

## 2.4 四个要求的实现

### 要求 A：图书详情接口引入 Redis 缓存（Cache-Aside）

#### Redis 是什么

Redis 是一个**内存数据库**，以 Key-Value 形式存数据。

| | MySQL | Redis |
|---|---|---|
| 存储位置 | 磁盘 | 内存 |
| 单次读延迟 | 毫秒级（SQL 解析、索引、磁盘 IO） | 微秒级 |
| 能承受的 QPS | 几千 | 十万级 |
| 数据模型 | 表、行、SQL | `key → value`，支持 String、Hash、List 等 |
| 过期 | 不支持 | 每个 key 可以设 TTL，到期自动删除 |

本项目只用了 String 类型：

```
bookstore:book:detail:1      → {"id":1,"title":"百年孤独",...}   TTL 1800~2100s
bookstore:book:detail:999999 → __NULL__                         TTL 120s（空对象，防穿透）
bookstore:lock:book:1        → <uuid>                           TTL 10s（互斥锁，防击穿）
```

#### Cache-Aside 是什么

Cache-Aside（旁路缓存）：**由应用代码自己决定什么时候读写缓存**，缓存放在数据库“旁边”，不自动同步。

**读：先读缓存，没有再查库并回填**
```
请求 → 读 Redis ─┬─ 命中 → 直接返回
                 └─ 没命中 → 查 MySQL → 写入 Redis（带 TTL）→ 返回
```

**写：先更新数据库，再删除缓存（不是更新缓存）**
```
修改图书 → 更新 MySQL → 事务提交 → 删除 Redis 对应 key（下次读时重建）
```

- 为什么是**删**而不是**改**：两个并发写都去改缓存，执行顺序可能交错，最后缓存里留下旧值；删除就没有这个问题。
- 为什么**提交后**再删：提交前删，别的线程可能马上读到还没提交的旧数据，又把旧值写回缓存。

评分点说的“读写缓存分离”就是指这个：**读路径负责填充缓存，写路径负责让缓存失效**。

#### 三个配置文件的关系

```
redis/docker-compose.yml       ① 运行环境：启动 Redis 服务，监听 localhost:6379
          │
          ▼
application.properties         ② 连接配置：spring.data.redis.host/port 指向 ①
          │                       + 自定义缓存参数（TTL、锁）
          ▼
pom.xml                        ③ 代码依赖：spring-boot-starter-data-redis
          │                       Spring Boot 自动配置出 StringRedisTemplate Bean
          ▼
BookCache.java                 注入 StringRedisTemplate，执行实际的 Redis 操作
```

**① `redis/docker-compose.yml`**：只负责把 Redis 跑起来，和 Java 代码无直接关系。

```yaml
image: redis:7.2-alpine
container_name: bookstore-redis
ports: - "6379:6379"
command: ["redis-server", "--appendonly", "no", "--save", ""]   # 关闭持久化，纯内存缓存
```

**② `pom.xml`**：提供 Java 客户端库（Lettuce + Spring Data Redis）。

```xml
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-data-redis</artifactId>
</dependency>
```

**③ `application.properties`**：

```properties
# 标准配置，Spring Boot 读取，用来创建 Redis 连接；必须和 docker-compose 暴露的端口一致
spring.data.redis.host=localhost
spring.data.redis.port=6379
spring.data.redis.timeout=2000ms

# 自定义配置，BookCache 构造函数通过 @Value 注入
bookstore.cache.book.ttl-seconds=1800          # 正常数据 TTL
bookstore.cache.book.ttl-jitter-seconds=300    # TTL 随机抖动（防雪崩）
bookstore.cache.book.null-ttl-seconds=120      # 空对象 TTL（防穿透）
bookstore.cache.book.lock-ttl-seconds=10       # 互斥锁过期时间（防击穿）
bookstore.cache.book.lock-retry-interval-ms=50
bookstore.cache.book.lock-max-retries=60
```

#### 代码怎么改的

核心思路：**Controller 基本不动，缓存逻辑集中在新增的 `BookCache`，由 Service 层调用**。

**① 新增 `…/cache/BookCache.java`**，对外两个方法：

```java
// 读：Cache-Aside 读路径（含防穿透、防击穿）
public Optional<BookDto> getOrLoad(Long id, Function<Long, Optional<BookDto>> dbLoader)
// 写：事务提交后删缓存
public void evictAfterCommit(Long id)
```

内部对 Redis 的调用：

| 操作 | Redis 命令 | 代码 |
|---|---|---|
| 读缓存 | `GET key` | `redis.opsForValue().get(key)` |
| 回写缓存 | `SET key json EX ttl` | `redis.opsForValue().set(key, json, Duration)` |
| 写空对象 | `SET key __NULL__ EX 120` | 同上 |
| 删除缓存 | `DEL key` | `redis.delete(key)` |
| 加锁 | `SET lock uuid NX EX 10` | `redis.opsForValue().setIfAbsent(lockKey, token, Duration)` |
| 解锁 | Lua：比对 token 再 DEL | `redis.execute(UNLOCK_SCRIPT, ...)` |

`BookDto` 用 Jackson `ObjectMapper` 转 JSON 存入，读出时反序列化。`dbLoader` 是函数参数，“怎么查库”由调用方传入，所以 `BookCache` 不依赖 Repository，方便单测。

**② 修改 `BookServiceImpl.getById`：读接口走缓存**

```java
// 修改前
public BookDto getById(Long id) {
    return bookRepository.findById(id).map(BookDto::from)
            .orElseThrow(() -> new BusinessException(404, "书籍不存在: id=" + id));
}

// 修改后
@Transactional(propagation = Propagation.NOT_SUPPORTED)   // 等锁的线程不占用数据库连接
@SentinelResource(value = "bookDetailQuery", blockHandler = "getByIdBlocked",
        exceptionsToIgnore = BusinessException.class)      // 熔断（要求 C）
public BookDto getById(Long id) {
    if (id == null || id <= 0) throw new BusinessException(404, "书籍不存在: id=" + id);
    return bookCache.getOrLoad(id,
                bookId -> bookRepository.findById(bookId).map(BookDto::from))   // 原查库逻辑变成回调
            .orElseThrow(() -> new BusinessException(404, "书籍不存在: id=" + id));
}
```

**③ 写操作：更新数据库后删缓存**。`BookServiceImpl` 的 `create` / `update` / `delete`，以及 `OrderServiceImpl` 下单扣库存（库存变了，图书详情缓存也过期了），都在写库后调用 `bookCache.evictAfterCommit(id)`：

```java
if (TransactionSynchronizationManager.isSynchronizationActive()) {
    registerSynchronization(new TransactionSynchronization() {
        public void afterCommit() { evict(id); }      // 在事务里：commit 成功后再删
    });
} else {
    evict(id);                                        // 没有事务就立即删
}
```

**④ `BookController`**：`GET /api/v1/book/{id}` 仍然只调用 `bookService.getById(id)`，**一行没改**。只是注入了 `BookCache`，新增两个调试接口：

- `GET /api/v1/admin/books/cache-stats`：查看 hits / nullHits / misses / dbLoads / lockWaits / redisFallbacks
- `DELETE /api/v1/admin/books/cache-stats`：清零统计

缓存放在 Service 层而不是 Controller 层，是因为下单这类内部调用也会读写图书数据，需要共用一套缓存规则。

**⑤ 降级**：Redis 不可用时 `getOrLoad` 捕获异常，直接查库，缓存故障不影响业务可用性。

---

### 要求 B：缓存治理（防穿透 + 防击穿，两个都做了）

#### 为什么要做缓存治理

普通的 Cache-Aside 只考虑了正常情况。在秒杀高并发下，有三种情况会让请求绕过缓存直接打到 MySQL：

| 问题 | 触发场景 | 后果 |
|---|---|---|
| **缓存穿透** | 请求的数据**根本不存在**（如恶意刷 `id=999999`） | 查不到 → 不写缓存 → 下次还没命中 → **每次都查库** |
| **缓存击穿** | **热点 key 刚好过期**，或秒杀刚开始还没缓存 | 同一瞬间上千个请求都没命中 → **同时查库、同时重建** |
| **缓存雪崩** | **大量 key 同一时刻过期** | 大面积失效，数据库承受全部流量 |

穿透示例：

```
GET /book/999999 → Redis 没有 → MySQL 没有 → 404，不写缓存
GET /book/999999 → Redis 没有 → MySQL 没有 → ...（每次都查库，命中率 0）
```

击穿示例：

```
t=0ms  热门书 id=1 缓存过期
t=1ms  1000 个线程同时 GET → 全部没命中
t=2ms  1000 个线程同时 SELECT ... WHERE id=1     ← 数据库瞬间压力暴增
t=50ms 1000 个线程各写一遍同样的缓存（重复劳动）
```

其实只要**一个线程**查库就够了，其余线程等它建好缓存再读。

#### 防穿透：缓存空对象 + 非法 id 拦截

思路：数据库查不到的结果**也写进缓存**，存特殊占位符 `__NULL__`。

**① 查库结果为空时写入占位符**（`BookCache.write`）

```java
public static final String NULL_VALUE = "__NULL__";

private void write(String key, BookDto dto) {
    if (dto == null) {
        redis.opsForValue().set(key, NULL_VALUE, Duration.ofSeconds(nullTtlSeconds));     // 120s
    } else {
        long jitter = ThreadLocalRandom.current().nextLong(ttlJitterSeconds + 1);
        redis.opsForValue().set(key, objectMapper.writeValueAsString(dto),
                Duration.ofSeconds(ttlSeconds + jitter));                                  // 1800+0~300s
    }
}
```

**② 读到占位符视为命中“不存在”**（`BookCache.read`）

```java
if (NULL_VALUE.equals(json)) {
    nullHits.incrementAndGet();
    return new CacheHit(Optional.empty());     // 命中，但结果是“不存在”
}
```

区分两种结果：`read()` 返回 `null` = 缓存里**没有这个 key**，需要查库；返回 `CacheHit(Optional.empty())` = 缓存**明确记录了不存在**，不查库。

**③ 非法 id 前置拦截**（`BookServiceImpl.getById`）：`id <= 0` 直接 404，连 Redis 都不访问，也不会写一堆垃圾 key。

设计细节：

- **空对象 TTL 只有 120s**：之后若真的新增了这本书，短 TTL 能很快失效；而且 `create` 会调 `evictAfterCommit(id)`，新增时会把占位符删掉。
- **为什么不用布隆过滤器**：需要启动时预加载所有 id，增删图书时同步维护，且不支持删除元素。本项目数据量小，空对象更简单可靠。缺点是攻击者每次换随机 id 会积累空 key，但 120s 自动过期，加上 Sentinel 限流也会挡住大部分。

#### 防击穿：Redis SETNX 分布式互斥锁

思路：没命中时所有线程先**抢一把锁**，只有抢到的线程查库重建；其余线程循环“睡一会儿 → 读缓存”，直到缓存建好。

为什么不用 `synchronized`：它只在一个 JVM 内有效，部署多个实例时每个实例都会有一个线程查库；Redis 锁所有实例共享，所以叫“分布式锁”。

```java
// BookCache.doGetOrLoad
CacheHit hit = read(key);
if (hit != null) return hit.value();

String lockKey = "bookstore:lock:book:" + id;
String token = UUID.randomUUID().toString();
for (int attempt = 0; attempt <= lockMaxRetries; attempt++) {     // 最多 60 次
    if (tryLock(lockKey, token)) {
        try {
            hit = read(key);                                       // ★ 双重检查
            if (hit != null) return hit.value();
            Optional<BookDto> loaded = dbLoader.apply(id);         // 只有这里查库
            write(key, loaded.orElse(null));
            return loaded;
        } finally {
            unlock(lockKey, token);                                // ★ 只释放自己的锁
        }
    }
    sleep(lockRetryIntervalMs);                                    // 没抢到：睡 50ms
    hit = read(key);
    if (hit != null) return hit.value();                           // 别人建好了
}
throw new BusinessException(503, "系统繁忙，请稍后重试");           // 约 3s 还没好，放弃
```

**加锁**：`SET lockKey token NX EX 10`

```java
redis.opsForValue().setIfAbsent(lockKey, token, Duration.ofSeconds(lockTtlSeconds));
```

- `NX`：key 不存在才设置成功。Redis 单线程执行命令，同一时刻只有一个客户端成功。
- `EX 10`：必须和 `NX` **在同一条命令里**。若拆成 `SETNX` + `EXPIRE` 两条，加锁后还没设过期进程就崩了，锁永远不释放。

**解锁**：Lua 脚本比对 token 后再删

```lua
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
else
    return 0
end
```

关键细节：

| 细节 | 不这样做的后果 |
|---|---|
| **双重检查** | A 刚建好缓存并释放锁，B 正好抢到锁，不再检查就会又查一次库 |
| **锁带 TTL** | 持锁线程崩溃后锁永不释放，所有请求卡住 |
| **锁值用 UUID token** | A 执行太久锁过期，B 拿到新锁；A 执行完直接 DEL 会**误删 B 的锁** |
| **Lua 解锁** | “GET 比对”和“DEL”分两步，中间锁可能刚好过期被别人拿走；Lua 在 Redis 中原子执行 |
| **等待有上限**（60×50ms≈3s） | 持锁线程卡住时，等待线程无限挂起，耗尽 Tomcat 线程池 |
| **`getById` 用 `NOT_SUPPORTED`** | 开事务的话等锁线程一直占着数据库连接，1000 个线程在等，连接池就耗尽了 |
| **Redis 异常降级直接查库** | Redis 宕机时图书详情接口也跟着不可用 |

#### 附加：防雪崩（TTL 随机抖动）

正常数据 TTL = 1800s + 0~300s 随机值。秒杀预热时一次性缓存很多书，若 TTL 都是 1800s，30 分钟后会同时过期；加抖动后分散在 30~35 分钟之间。验证输出里的 `TTL: 1931 秒` 就是 1800 + 131。

#### 小结

| 问题 | 方案 | 代码位置 | 证据 |
|---|---|---|---|
| 穿透 | 缓存空对象 `__NULL__`（120s）+ 非法 id 前置拦截 | `BookCache.write/read`、`BookServiceImpl.getById` | verify 第 2 节：3 次请求只查库 1 次 |
| 击穿 | `SET NX EX` 互斥锁、双重检查、token+Lua 解锁、等待上限 | `BookCache.doGetOrLoad/tryLock/unlock` | `BookCacheRedisTest`：100 线程只查库 1 次 |
| 雪崩 | TTL 加 0~300s 随机抖动 | `BookCache.write` | verify 第 1 节：TTL 1931s |

---

### 要求 C：限流熔断（Sentinel）

#### 为什么需要

| 机制 | 管什么 | 效果 |
|---|---|---|
| **缓存** | 每个请求的**成本** | 读 Redis 而不是 MySQL |
| **限流** | 请求的**数量** | 超过阈值的请求在入口直接拒绝，返回 429，不进入业务逻辑 |
| **熔断** | 下游的**健康状况** | 下游（数据库）故障时暂停调用，直接返回降级结果，等它恢复 |

缓存只让请求变便宜，但请求仍全部进入应用：每个都占一个 Tomcat 线程、访问一次 Redis。秒杀流量可能是平时的几百倍，恶意脚本每秒刷几千次，应用本身也会被压垮。

**为什么选 Sentinel 而不是 Spring Cloud Gateway**：本项目只有一个 Spring Boot 后端，没有网关层。Gateway 需要独立部署一个服务并配置路由；Sentinel 以库的形式嵌入应用，加一个依赖即可，限流和熔断都支持。

#### 引入 Sentinel

**① `pom.xml`**

```xml
<properties>
    <spring-cloud.version>2023.0.3</spring-cloud.version>
    <spring-cloud-alibaba.version>2023.0.1.0</spring-cloud-alibaba.version>
</properties>

<dependencyManagement>   <!-- 导入两个 BOM，统一版本，与 Spring Boot 3.2.5 兼容 -->
    spring-cloud-dependencies
    spring-cloud-alibaba-dependencies
</dependencyManagement>

<dependency>
    <groupId>com.alibaba.cloud</groupId>
    <artifactId>spring-cloud-starter-alibaba-sentinel</artifactId>   <!-- 版本由 BOM 管理 -->
</dependency>
```

**② `application.properties`**

```properties
spring.cloud.sentinel.eager=true                                         # 启动即初始化，不等第一个请求
spring.cloud.sentinel.filter.url-patterns=/api/v1/book/**,/api/v1/books  # 只拦截这些 URL
spring.cloud.sentinel.transport.port=8719                                # 命令端口（可查规则）
#spring.cloud.sentinel.transport.dashboard=localhost:8858                # 可选：控制台
```

**③ 自动配置做了什么**（不需要写额外代码）

- **注册 `SentinelWebInterceptor`**（Spring MVC 拦截器）：匹配 `url-patterns` 的请求进入 Controller 前先过 Sentinel。资源名是 **Controller 上的 URL 模板**而不是实际路径：

  ```
  GET /api/v1/book/1    ─┐
  GET /api/v1/book/2    ─┼→ 资源名都是 "/api/v1/book/{id}"，一起计数
  GET /api/v1/book/999  ─┘
  ```

  如果按实际路径计数，每个 id 都有独立的 5 QPS，攻击者轮换 id 就能绕过。

- **注册 `SentinelResourceAspect`**（AOP 切面）：让 `@SentinelResource` 生效。

结果是**两层保护**（见 2.2 架构图）：限流放在入口，越早拒绝越省资源；熔断放在离数据库最近的地方，因为它判断的是下游是否健康。

#### 配置规则（`…/governance/SentinelRuleConfig.java`，`@PostConstruct` 启动时加载）

**限流规则 FlowRule**

```java
FlowRule flow = new FlowRule("/api/v1/book/{id}");             // 资源：图书详情接口
flow.setGrade(RuleConstant.FLOW_GRADE_QPS);                    // 按 QPS 统计（另一种是并发线程数）
flow.setCount(bookDetailQps);                                  // 5，来自 bookstore.sentinel.book-detail.qps
flow.setLimitApp(RuleConstant.LIMIT_APP_DEFAULT);              // 不区分调用来源
flow.setControlBehavior(RuleConstant.CONTROL_BEHAVIOR_DEFAULT); // 超出直接拒绝（快速失败）
FlowRuleManager.loadRules(List.of(flow));
```

| controlBehavior | 行为 | 适合 |
|---|---|---|
| **快速失败（DEFAULT）** ✅ | 超出立即拒绝 | 秒杀；作业要求“超出返回 429” |
| Warm Up | 阈值从低逐渐升到 5 | 冷启动需要预热 |
| 排队等待 | 超出的排队匀速放行 | 削峰填谷，但请求变慢、不返回 429 |

**熔断规则 DegradeRule**

```java
DegradeRule degrade = new DegradeRule("bookDetailQuery");
degrade.setGrade(RuleConstant.DEGRADE_GRADE_EXCEPTION_RATIO);  // 按异常比例
degrade.setCount(0.5);               // 异常比例 > 50%
degrade.setMinRequestAmount(5);      // 窗口内至少 5 个请求才判断
degrade.setStatIntervalMs(10000);    // 统计窗口 10s
degrade.setTimeWindow(10);           // 熔断持续 10s
DegradeRuleManager.loadRules(List.of(degrade));
```

熔断器状态转换：

```
        异常比例 > 50%
CLOSED ───────────────→ OPEN（10s 内所有请求直接降级，不访问数据库）
  ▲                       │ 10s 后
  │ 试探成功               ▼
  └──────────────── HALF_OPEN（放行 1 个试探请求）
                          │ 试探失败
                          └──→ 回到 OPEN
```

`exceptionsToIgnore = BusinessException.class`：查询不存在的书会抛 404 的 `BusinessException`，若也算异常，攻击者刷不存在的 id 就能把异常比例刷过 50%，让正常用户也被熔断。所以只有数据库连接失败这类**系统异常**才计入。

所有阈值都可在 `application.properties` 修改，不用改代码：

```properties
bookstore.sentinel.book-detail.qps=5
bookstore.sentinel.book-detail.degrade.exception-ratio=0.5
bookstore.sentinel.book-detail.degrade.min-request-amount=5
bookstore.sentinel.book-detail.degrade.stat-interval-ms=10000
bookstore.sentinel.book-detail.degrade.time-window-seconds=10
```

#### 被拦截后返回什么

**限流 → 429**（`…/governance/SentinelBlockHandler.java`）。Sentinel 默认返回纯文本 `Blocked by Sentinel (flow limiting)`，状态码也不是 429。实现 `BlockExceptionHandler` 并注册为 `@Component`，自动配置会用它替换默认处理：

```java
if (e instanceof DegradeException) {
    status = 503;  message = "服务熔断降级中，请稍后重试";
} else if (e instanceof FlowException) {
    status = 429;  message = "请求过于频繁，已被限流（Too Many Requests），请稍后重试";
} else {
    status = 429;  message = "请求被系统保护规则拦截，请稍后重试";      // 系统规则、热点参数等
}
response.setStatus(status);
response.setHeader("Retry-After", "1");                                // HTTP 规范：1 秒后重试
objectMapper.writeValue(response.getOutputStream(), ApiResponse.fail(status, message));
```

**熔断 → 503**（`@SentinelResource` 的 `blockHandler`）：

```java
public BookDto getByIdBlocked(Long id, BlockException ex) {
    throw new BusinessException(503, "图书详情服务暂时不可用（已熔断降级），请稍后重试");
}
// → GlobalExceptionHandler 转成 HTTP 503 + JSON
```

> 熔断规则配在方法资源上，所以实际走的是这条 `blockHandler` 路径；`SentinelBlockHandler` 里的 `DegradeException` 分支只有在 URL 资源上也配了熔断规则时才会执行，属于兜底代码。

---

### 要求 D：压测并验证 429

压测工具三套，命令见第一部分：

| 工具 | 文件 | 说明 |
|---|---|---|
| Python 压测脚本 | `scripts/hw7_loadtest.py` | 匀速 / 突发两种模式，按秒统计 200 和 429 |
| JMeter | `jmeter/hw7-book-detail-ratelimit.jmx` | 50 线程、Ramp-up 1s、循环 4 次 = 200 请求；含“汇总报告”“察看结果树” |
| curl + xargs | 命令行 | `seq 100 \| xargs -P 50 …` 最快演示 |

实测结果（`hw7-evidence/verify-output.txt` 第 5、6 节）：

```
匀速 20 req/s × 5s：
  第 0 秒: 200 × 7    429 × 13
  第 1 秒: 200 × 5    429 × 15      ← 之后每秒稳定放行 5 个
  第 2 秒: 200 × 5    429 × 15
  第 3 秒: 200 × 5    429 × 15
  第 4 秒: 200 × 5    429 × 15
  合计：200 × 27，429 × 73
突发 100 个并发：200 × 5，429 × 95
429 响应体：{"code":429,"message":"请求过于频繁，已被限流（Too Many Requests），请稍后重试","data":null}
对照组 /api/v1/books（无规则）：30 个并发全部 200
```

## 2.5 五个评分点

### [1 分] 成功集成 Redis 并实现了数据的读写缓存分离

- 依赖 `spring-boot-starter-data-redis`，Redis 由 `redis/docker-compose.yml` 启动，`application.properties` 配置连接。
- **读**：`BookServiceImpl.getById` → `BookCache.getOrLoad`，命中直接返回，未命中查库回写（带 TTL）。
- **写**：图书增删改、下单扣库存都**先更新数据库，事务提交后删缓存**（`evictAfterCommit` + `afterCommit`）。
- 证据：verify 第 1 节 `dbLoads=1, hits=1`、TTL 1931s；第 3 节 PUT 后 `EXISTS` 由 1 → 0。截图 `hw7-evidence/cache-redis.png`。

### [1 分] 成功实现了防穿透或防击穿的底层代码逻辑

两个都实现了：

- **防穿透**：缓存空对象 `__NULL__`（TTL 120s）+ `id<=0` 前置拦截。证据：3 次请求不存在的 id，只查库 1 次（`nullHits=2`）。
- **防击穿**：`SET NX EX` 分布式锁 + 双重检查 + UUID token + Lua 原子解锁 + 等待上限。证据：`BookCacheRedisTest` 100 线程并发访问冷 key（模拟 300ms 慢查询），`dbLoads=1, lockWaits=99, hits=99`。
- 附加防雪崩：TTL 随机抖动。

### [1 分] 成功引入 Sentinel 或 Spring Cloud Gateway 等治理组件

- `pom.xml`：`spring-cloud-starter-alibaba-sentinel` + Spring Cloud / Spring Cloud Alibaba BOM。
- `application.properties`：`eager=true`、`filter.url-patterns`、`transport.port`。
- 自动注册 `SentinelWebInterceptor`（URL 资源）和 `SentinelResourceAspect`（`@SentinelResource` 方法资源）。
- 证据：启动日志 `[Sentinel] 已加载限流规则…`；`curl localhost:8719/getRules?type=flow`。

### [1 分] 正确配置了针对该接口的限流/熔断规则

- **限流**：`FlowRule("/api/v1/book/{id}")`，QPS 模式，阈值 5，快速失败。
- **熔断**：`DegradeRule("bookDetailQuery")`，异常比例 > 50%（≥5 请求 / 10s 窗口）熔断 10s，业务 404 不计入。
- **响应**：`SentinelBlockHandler` 限流 → 429 + `Retry-After: 1`；熔断 → 503 降级信息。
- 阈值全部外置到 `application.properties`。
- 证据：对照组无规则接口全部 200，说明规则精准作用于该接口。

### [1 分] 提供并发压测工具触发 429 限流响应的截图

- 现有：`hw7-evidence/ratelimit-429.png`（Python 压测脚本输出）、`verify-report.png`、`loadtest-*.json`。
- ⚠️ **需补**：JMeter GUI“察看结果树 429”和“汇总报告”截图（或 Postman/Apifox Runner 截图），因为评分点点名了这类工具。操作见第一部分第 4 节。

## 2.6 提交包

`hw7-submission.zip` 只包含自己写的源码、脚本、文档和证据（33 个文件），不含第三方 Jar：

```
backend/HW7_REDIS_SENTINEL.md
backend/pom.xml
backend/src/main/resources/application.properties
backend/src/main/java/com/bookstore/cache/BookCache.java
backend/src/main/java/com/bookstore/governance/SentinelRuleConfig.java
backend/src/main/java/com/bookstore/governance/SentinelBlockHandler.java
backend/src/main/java/com/bookstore/service/impl/BookServiceImpl.java
backend/src/main/java/com/bookstore/service/impl/OrderServiceImpl.java
backend/src/main/java/com/bookstore/controller/BookController.java
backend/src/test/java/com/bookstore/cache/BookCacheRedisTest.java
backend/src/test/java/com/bookstore/service/impl/{BookServiceImplTest,OrderServiceImplTest}.java
backend/redis/docker-compose.yml
backend/jmeter/hw7-book-detail-ratelimit.jmx
backend/scripts/{hw7_verify.sh,hw7_loadtest.py,hw7_render_evidence.py}
backend/hw7-evidence/*
```

---

# 第三部分：延伸问答

## Q1：TTL 是什么？

TTL = **Time To Live（存活时间）**，key 在 Redis 里还能保留多少秒，到期 Redis **自动删除**，不需要程序删。

```bash
SET bookstore:book:detail:1 '{"id":1,...}' EX 1800   # 写入时设置 TTL
TTL bookstore:book:detail:1                          # → 1931（剩余秒数）
# 到期后
GET bookstore:book:detail:1                          # → (nil)
```

Java 中对应 `set(key, value, Duration.ofSeconds(...))` 的第三个参数。

**为什么缓存需要 TTL**：缓存是数据库的副本，可能不一致。TTL 是兜底：就算某次删缓存失败（Redis 网络抖动、有人直接改了数据库），旧数据最多存活一个 TTL；不常访问的 key 过期后也会释放内存。

| key | TTL | 原因 |
|---|---|---|
| 正常数据 | 1800s + 0~300s 随机 | 图书信息不常变，可以久一点；随机值防雪崩 |
| 空对象 `__NULL__` | 120s | 这本书以后可能被新增，“不存在”不能保存太久 |
| 互斥锁 | 10s | 持锁线程崩溃时自动释放，避免死锁 |

## Q2：为什么防击穿写在 `doGetOrLoad`，防穿透写在 `read/write`？

严格说，两者都从 `doGetOrLoad` 开始处理，`read/write` 是它调用的辅助函数。代码放在不同位置，是因为**问题性质不同**：

| | 缓存穿透 | 缓存击穿 |
|---|---|---|
| 本质 | **数据表示**问题：缓存无法表示“这本书不存在” | **并发时序**问题：很多线程同一时刻走到查库这一步 |
| 需要改的 | 缓存里**存什么、怎么解读** | **谁能去查库、其他线程怎么等** |
| 适合放在 | 负责编码/解码的 `read` / `write` | 负责整体流程的 `doGetOrLoad` |

**穿透是数据格式问题**。原始 Cache-Aside 缓存只有两种状态：“有值”和“没有值（不知道，要查库）”，“确定不存在”**存不进去**。解决办法是增加第三种状态：

```
JSON 字符串   → 存在，内容是 {...}
"__NULL__"   → 确定不存在
没有这个 key  → 不知道，需要查库
```

这只改了值的编码方式，和并发无关，所以集中在 `write`（编码）和 `read`（解码）。`doGetOrLoad` 主流程**完全不感知空对象**：`read` 返回非 null 就是命中，是“有”还是“确定没有”交给上层 `Optional` 区分。

**击穿是执行流程问题**。缓存里的数据本身没问题，问题是 1000 个线程同时发现没命中、同时查库。必须改“没命中之后怎么办”这段流程：

```
原来：没命中 → 查库 → 回写
现在：没命中 → 抢锁 ─┬─ 抢到 → 再检查一次 → 查库 → 回写 → 解锁
                     └─ 没抢到 → 等 50ms → 再读缓存 → 循环
```

抢锁、双重检查、等待、超时都是流程控制，只能写在调度流程的 `doGetOrLoad` 里；`read/write` 只管一次读写，不知道有其他线程。

```java
private Optional<BookDto> doGetOrLoad(Long id, ...) {
    CacheHit hit = read(key);               // ← 【穿透】读到 __NULL__ 也算命中
    if (hit != null) return hit.value();
    for (...) {
        if (tryLock(lockKey, token)) {      // ← 【击穿】只有一个线程能进
            try {
                hit = read(key);            // ← 【击穿】双重检查
                if (hit != null) return hit.value();
                Optional<BookDto> loaded = dbLoader.apply(id);
                write(key, loaded.orElse(null));   // ← 【穿透】查不到写 __NULL__
                return loaded;
            } finally {
                unlock(lockKey, token);     // ← 【击穿】
            }
        }
        sleep(...);                         // ← 【击穿】没抢到就等
        hit = read(key);                    // ← 【穿透】等到的也可能是 __NULL__
        if (hit != null) return hit.value();
    }
}
```

**两者互相配合**：攻击者用 1000 个并发**同时**访问不存在的 `id=999999`：

1. **锁**保证 1000 个线程中只有 1 个查库；
2. **空对象**让这 1 个线程写入 `__NULL__`，其余 999 个以及之后 120s 内的请求都直接从缓存得到“不存在”。

只有空对象没有锁：第一波 1000 个并发仍全部查库。只有锁没有空对象：每一波结束锁释放，下一波还要再查一次库。

## Q3：Cache-Aside 写操作为什么是“先更新库、再删缓存”，不是“先删缓存、再更新库”？

先删缓存的话，在“删缓存”和“更新库”之间，另一个读请求没命中缓存，会把**旧值**查出来写回缓存，之后缓存里一直是旧数据，直到 TTL 过期。先更新库再删缓存，这个窗口就小得多。再加上“提交后才删”（`afterCommit`），保证别的线程查库时能读到新值。

## Q4：Sentinel 的 QPS 是怎么统计的？为什么第 0 秒放行了 7 个？

Sentinel 用**滑动窗口**统计 QPS：1 秒分成 2 个 500ms 的小桶，每次请求看“最近 1 秒（两个桶）的总数”是否超过阈值。压测脚本的“第 0 秒”是从脚本启动开始计时的，和 Sentinel 的桶边界没对齐，一个脚本秒可能跨了两个统计窗口，所以开头会多放几个。之后就稳定在每秒 5 个。

## Q5：为什么限流资源名是 `/api/v1/book/{id}` 而不是 `/api/v1/book/1`？

Sentinel 的 Spring MVC 拦截器取的是 Spring 匹配到的 **URL 模板**（`HandlerMapping.BEST_MATCHING_PATTERN_ATTRIBUTE`）。所有 id 共享一个资源、一起计数，攻击者换 id 也绕不过 5 QPS。同时资源数量固定，不会因为 id 无限多而撑爆 Sentinel 的统计内存。

## Q6：限流在 Redis 和数据库之前，那缓存还有意义吗？

有。两者解决的问题不同：限流限制**进入的请求数量**，缓存降低**每个请求的成本**。5 QPS 是作业演示值，真实系统阈值会是几千，这几千个请求如果都查 MySQL，数据库仍然扛不住，所以要靠缓存。反过来，只有缓存没有限流，恶意流量会把应用线程池、Redis 连接都打满。

## Q7：MySQL 版本？

本机是 **MySQL 8.4.9**（Homebrew，arm64），没有 “0.8.4” 这个版本。连接参数 `root/123`，库 `bookstore`，6 张表：`audit_log`、`books`、`cart_item`、`order_item`、`orders`、`users`。图书表是 **`books`**（`Book.java` 上 `@Table(name = "books")`），压测请求的 `id=1` 是《百年孤独》。

## Q8：JMeter 汇总报告的错误率为什么是 95% 左右？

**符合预期，说明限流在工作，不是 bug。**

1. **JMeter 怎么算错误**：默认只看状态码，2xx/3xx 成功，4xx/5xx 都算错误，所以 **429 被当作错误**。错误率其实就是“被限流的比例”。

2. **为什么约 95%**：

   | 项目 | 值 |
   |---|---|
   | 线程数 × 循环次数 | 50 × 4 = **200** 个请求 |
   | Ramp-up | 1 秒 |
   | 单个请求耗时 | 几毫秒（从 Redis 读） |
   | 限流阈值 | **每秒 5 个** |

   200 个请求在 1~2 秒内发完，Sentinel 每秒只放 5 个：

   ```
   成功数 ≈ 5 × 持续秒数 ≈ 5 ~ 10
   错误率 ≈ (200 − 10) / 200 ≈ 95% ~ 97.5%
   ```

   **发送越快错误率越高**，因为放行数固定每秒 5 个：

   | 发送速率 | 每秒成功 | 每秒被限流 | 错误率 |
   |---|---|---|---|
   | 5 req/s | 5 | 0 | 0% |
   | 20 req/s | 5 | 15 | 75% |
   | 100 req/s | 5 | 95 | 95% |
   | ≥ 200 req/s | 5 | 其余全部 | ≥ 97.5% |

   verify 里匀速 20 req/s 的错误率 73% 接近 75%（第 0 秒多放了 2 个，见 Q4）。

3. **确认错误全是 429**：GUI 点开红色请求看 `Response code: 429`；或命令行
   `awk -F, 'NR>1{print $4}' hw7-evidence/jmeter.jtl | sort | uniq -c`，只应出现 200 和 429。

4. **想调整效果**：
   - 想让“每秒 5 个”更明显：线程组勾选“调度器”持续 10s、循环“永远”，加“常数吞吐量定时器”每分钟 1200（20 req/s），错误率约 75%。
   - 不想 429 显示红色：加“响应断言”勾选 Ignore Status、匹配 `200|429`。但作业就是要证明被限流，**保留红色 429 更直观**，建议不改。

## Q9：当前实现有哪些局限？（答辩可能被问）

1. **熔断没有压测证据**：证据只覆盖限流 429。评分点写的是“限流/熔断”，有限流已够；若要演示熔断，可在压测过程中停掉 MySQL（`brew services stop mysql`）并清掉缓存，观察接口从 500 变成 503 降级信息。
2. **规则只在内存中**：启动时由代码加载，从 Sentinel 控制台改的规则重启后丢失。生产环境通常持久化到 Nacos 等配置中心。
3. **单机限流**：部署 3 个实例时总限额是 15 QPS。要全局 5 QPS，需 Sentinel 集群流控或在网关统一限流。
4. **空对象会积累**：攻击者每次换随机 id，Redis 会积累大量 `__NULL__` key（120s 后过期）。数据量大时可换成布隆过滤器。
5. **缓存与数据库短暂不一致**：删缓存失败时，旧数据最多保留一个 TTL（30~35 分钟）。更严格可以加“延迟双删”或订阅 binlog 删缓存。

## Q10：答辩一句话总结

- **缓存**：Cache-Aside，读走缓存、写后删缓存，让单次请求更便宜。
- **穿透**是“查的数据不存在”，用缓存空对象解决；**击穿**是“热点 key 失效时一大批并发同时查库”，用 Redis 分布式锁保证只有一个线程查库。
- **限流**用 Sentinel，对 `/api/v1/book/{id}` 配置 QPS ≤ 5、快速失败，超出返回 429；**熔断**按异常比例触发，返回 503 降级信息。
