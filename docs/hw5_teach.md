# 作业 5 讲解：Kafka 异步下单 + SSE 实时推送

> 代码目录：`backend/`（下文路径均相对于 `backend/`，Java 包前缀 `src/main/java/com/bookstore/` 省略为 `…/`）
>
> 结构：**第一部分** 全流程运行命令 → **第二部分** 作业要求与 5 个评分点的实现 → **第三部分** 延伸问答（原理补充）

---

# 第一部分：全流程运行命令

## 0. 前置：Docker 与 MySQL

```bash
# 打开 Docker Desktop，等待菜单栏图标变成 running
open -a Docker
docker info > /dev/null && echo "docker ok"

# 启动 MySQL（Homebrew mysql@8.4；账号 root/123，库名 bookstore，见 application.properties）
brew services start mysql@8.4
mysql -uroot -p123 -e "CREATE DATABASE IF NOT EXISTS bookstore DEFAULT CHARSET utf8mb4;"
```

## 1. 启动单节点 Kafka（KRaft 模式）

```bash
cd /Users/zhuolifeng/work_dir/Web/backend
docker compose -f kafka/docker-compose.yml up -d

# 验证容器运行、Kafka 可访问（首次为空，后端启动后会自动创建 order-events）
docker ps --filter name=bookstore-kafka
docker exec bookstore-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list
```

## 3. 启动后端

```bash
cd /Users/zhuolifeng/work_dir/Web/backend

# 前台运行
mvn spring-boot:run

# 或：后台运行并写日志
nohup mvn spring-boot:run > logs/hw5-backend.log 2>&1 &
tail -f logs/hw5-backend.log
```

看到 `Started ...Application` 即成功。确认 topic 已自动创建：

```bash
docker exec bookstore-kafka /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server localhost:9092 --describe --topic order-events
```

## 4. 演示（另开一个终端）

种子数据中的管理员账号：`admin / admin123`（`src/main/resources/data.sql`）。

### 4a. 命令行脚本演示

```bash
cd /Users/zhuolifeng/work_dir/Web/backend

# 成功场景：202 立即返回 → SSE 推 PROCESSING → 约 3s 后推 SUCCESS
DEMO_USER=admin DEMO_PASS=admin123 BOOK_ID=1 QTY=1 ./scripts/demo_async_order.sh

# 失败场景：库存不足 → SSE 推 FAILED
DEMO_USER=admin DEMO_PASS=admin123 BOOK_ID=2 QTY=9999 ./scripts/demo_async_order.sh
```

### 4b. 浏览器演示（适合截图 / 录屏）

```bash
open http://localhost:8080/order-queue-demo.html
```

依次：登录 → 加入购物车 → 提交订单。日志区依次显示 202 响应与 SSE 推送；处理期间点击「证明页面未阻塞」按钮可证明前端未被阻塞。

### 4c. 手动 curl 逐步演示（可选）

```bash
TOKEN=$(curl -s -X POST localhost:8080/api/v1/users/login -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["data"]["token"])')

# 加购
curl -s -X POST localhost:8080/api/v1/cart -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"bookId":1,"quantity":1}'

# 提交订单 → 观察 HTTP/1.1 202 与 queueId
curl -i -X POST localhost:8080/api/orders -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"receiver":"张三","phone":"13800138000","province":"上海","city":"上海","address":"东川路800号","payment":"wechat"}'

# 订阅 SSE（把 <queueId> 换成上一步返回的值）
curl -N "localhost:8080/api/orders/<queueId>/stream?token=$TOKEN"
```

## 5. 查看 Kafka 中的数据（截图用）

```bash
# topic 中的订单 JSON（Ctrl+C 退出）
docker exec bookstore-kafka /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server localhost:9092 --topic order-events --from-beginning --property print.key=true

# 消费组位点与积压（LAG=0 表示全部处理完）
docker exec bookstore-kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --describe --group bookstore-order-consumer
```

## 6. 重新生成截图（可选）

```bash
python3 scripts/hw5_render_evidence.py   # 读取 hw5-evidence/ 中的文本输出，渲染成 PNG
```

## 7. 停止

```bash
pkill -f 'spring-boot:run'                          # 后台运行的后端（前台直接 Ctrl+C）
docker compose -f kafka/docker-compose.yml down     # 注意：未挂 volume，topic 数据会一起清除
docker compose -f redis/docker-compose.yml down
brew services stop mysql@8.4
```

## 8. 常见问题

| 现象 | 处理 |
|---|---|
| POST 返回 503「订单队列暂不可用」 | Kafka 未启动或 9092 不通，`docker ps` 检查 |
| 后端启动报 MySQL 连接失败 | `brew services start mysql@8.4`，确认 root 密码为 `123` |
| 8080 被占用 | `lsof -i :8080` 查看占用进程，确认后再停 |
| 返回 400「购物车为空」 | 先加购（脚本第 2 步会自动加购） |
| `Cannot connect to the Docker daemon` | Docker Desktop 未启动，`open -a Docker` |

---

# 第二部分：作业要求与评分点实现

## 2.1 作业要求（hw5.docx）

> 背景：促销活动中，用户提交订单后需要排队处理。为了不阻塞前端，结合消息队列与服务器推送技术。

1. 本地启动单节点 Kafka。
2. **事件驱动**：`POST /api/orders` 立即将订单 JSON 投递至 Kafka Topic `order-events`，返回 **202 Accepted** 及排队 ID。
3. **异步消费**：配置 `@KafkaListener` 消费该 Topic，模拟扣减库存耗时操作。
4. **实时推送**：暴露 `/api/orders/{id}/stream`（SSE），消费者处理完订单后实时推送成功或失败结果。

## 2.2 四个要求的实现

### 要求 1：本地单节点 Kafka

- `kafka/docker-compose.yml`：`apache/kafka:3.7.0`，**KRaft 模式**（无需 ZooKeeper），同一节点兼任 broker + controller，对外 `localhost:9092`。参数详解见第三部分 3.1。
- `pom.xml` 新增依赖 `spring-kafka`。
- `application.properties`：

```properties
spring.kafka.bootstrap-servers=localhost:9092
bookstore.kafka.order-topic=order-events
bookstore.kafka.consumer-group=bookstore-order-consumer
bookstore.order.process-delay-ms=3000     # 模拟扣库存耗时
bookstore.order.sse-timeout-ms=300000     # SSE 连接超时
```

### 要求 2：POST 投递 Kafka 并返回 202

`…/controller/AsyncOrderController.java#submit()`：

1. 从 JWT 取 `userId`，读取购物车，组装 `OrderEvent`（`queueId`=UUID、`userId`、收货信息、书籍列表、提交时间）。
2. **先** `sseHub.register(queueId, userId)` 登记为 `QUEUED`，**再** `producer.send(event)`（原因见 3.2）。
3. 投递失败 → `unregister` 回滚登记 → 返回 503。
4. 成功 → `ResponseEntity.status(HttpStatus.ACCEPTED)`，返回 `queueId`、`status=QUEUED`、`streamUrl`。

```java
sseHub.register(event.getQueueId(), userId);
try {
    producer.send(event);
} catch (RuntimeException e) {
    sseHub.unregister(event.getQueueId());
    throw e;
}
return ResponseEntity.status(HttpStatus.ACCEPTED)
        .body(ApiResponse.ok("订单已受理，正在排队处理", data));
```

### 要求 3：@KafkaListener 异步消费

`…/messaging/OrderEventConsumer.java`：

```java
@KafkaListener(topics = "${bookstore.kafka.order-topic}",
               groupId = "${bookstore.kafka.consumer-group}")
public void onOrderEvent(ConsumerRecord<String, String> record) {
    OrderEvent event = objectMapper.readValue(record.value(), OrderEvent.class);
    sseHub.publish(of(queueId, PROCESSING, "正在扣减库存…"));
    Thread.sleep(processDelayMs);                                   // 模拟耗时 3s
    OrderDto order = orderService.createFromItems(userId, shipping, items); // 真实落库 + 扣库存
    // 成功 → SUCCESS（含 orderId/orderNo/totalAmount）；BusinessException（如库存不足）→ FAILED
    sseHub.publish(result);
}
```

配套：`OrderServiceImpl` 抽出公共的 `placeOrder()`，新增 `createFromItems()`；下单后只删除**本次购买的书**（`CartItemRepository.deleteByUserIdAndBookIdIn`），排队期间新加入购物车的书不受影响。

### 要求 4：SSE 实时推送

- `AsyncOrderController#stream()`：`produces = TEXT_EVENT_STREAM_VALUE`，返回 `SseEmitter`；先校验 `isOwnedBy`，只允许本人订阅。
- `…/messaging/OrderSseHub.java`：维护「queueId → 最新状态 + 订阅者列表」。
- `JwtAuthenticationFilter`：浏览器 `EventSource` 不能带请求头，SSE 接口支持 `?token=<JWT>`。
- `SecurityConfig`：放行 `DispatcherType.ASYNC / ERROR` 二次分派（原因见 3.7）。

## 2.3 五个评分点

### [1 分] 成功配置并使用 KafkaProducer 发送订单事件

**配置**：`…/config/KafkaConfig.java`

```java
@Bean NewTopic orderEventsTopic()                 // 启动时自动建 order-events：1 分区 1 副本
@Bean ProducerFactory<String,String> producerFactory() {
    BOOTSTRAP_SERVERS = localhost:9092
    KEY/VALUE_SERIALIZER = StringSerializer       // key=queueId，value=订单 JSON
    ACKS = "all"; ENABLE_IDEMPOTENCE = true       // 可靠投递 + 重试不重复
    MAX_BLOCK_MS = 5000; DELIVERY_TIMEOUT_MS = 10000; REQUEST_TIMEOUT_MS = 5000
                                                  // Kafka 不可用时快速失败，不让 HTTP 长时间挂起
}
@Bean KafkaTemplate<String,String> kafkaTemplate(...)
```

**使用**：`…/messaging/OrderEventProducer.java#send()`

```java
String json = objectMapper.writeValueAsString(event);
SendResult<String,String> r = kafkaTemplate.send(topic, event.getQueueId(), json)
                                           .get(10, TimeUnit.SECONDS);   // 等 broker ack（毫秒级）
log.info("订单事件已投递 queueId={} topic={} partition={} offset={}", ...);
```

等待 ack 后才返回 202，保证"已受理"的订单一定已经进入队列；真正耗时的扣库存交给消费者。

### [1 分] 成功配置 KafkaConsumer 并能拉取消息进行异步处理

**配置**：`KafkaConfig`

```java
@Bean ConsumerFactory<String,String> consumerFactory() {
    GROUP_ID = bookstore-order-consumer
    KEY/VALUE_DESERIALIZER = StringDeserializer
    AUTO_OFFSET_RESET = "earliest"
    ENABLE_AUTO_COMMIT = false                    // 由监听容器在处理后提交位点
}
@Bean ConcurrentKafkaListenerContainerFactory kafkaListenerContainerFactory(...) {
    setConcurrency(1)                             // 单线程顺序消费 → 天然排队
}
```

**使用**：`OrderEventConsumer` 的 `@KafkaListener`（见 2.2 要求 3）。

**"异步"的证据**：Producer 在 HTTP 线程 `http-nio-8080-exec-*` 上执行，Consumer 在 Spring Kafka 容器线程 `KafkaListenerEndpointContainer#0-0-C-1` 上执行，日志可见（`hw5-evidence/backend-console.log`）。

### [1 分] 成功实现了基于 Spring SseEmitter 的 SSE 接口

**接口**：

```java
@GetMapping(value = "/{id}/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
public SseEmitter stream(@PathVariable("id") String queueId, HttpServletRequest request) {
    Long userId = requireUserId(request);
    if (!sseHub.isOwnedBy(queueId, userId)) throw new BusinessException(404, "排队单不存在或已过期");
    return sseHub.subscribe(queueId);
}
```

**实现**：`OrderSseHub#subscribe()`

```java
SseEmitter emitter = new SseEmitter(sseTimeoutMs);         // 5 分钟超时
emitter.onCompletion(() -> entry.emitters.remove(emitter));
emitter.onTimeout(() -> { entry.emitters.remove(emitter); emitter.complete(); });
emitter.onError(ex -> entry.emitters.remove(emitter));
synchronized (entry) {
    send(emitter, entry.latest);                            // 先推当前状态
    if (current.isFinal()) emitter.complete();              // 已终态 → 推完即关
    else entry.emitters.add(emitter);                       // 否则加入订阅列表
}
return emitter;
```

事件格式：`id: <queueId>-<STATUS>`、`event: order-status`、`data: <OrderStatusMessage JSON>`。

### [1 分] 将消费者处理结果与 SSE 推送打通，实现状态回调

消费者在处理前后各调用一次 `sseHub.publish(...)`；`OrderSseHub#publish()`：

```java
Entry entry = entries.get(msg.getQueueId());
if (entry == null) { log.warn(...); return; }               // 未登记 → 忽略
synchronized (entry) {
    entry.latest = msg;                                     // 记录最新状态
    for (SseEmitter emitter : entry.emitters)
        if (send(emitter, msg) && msg.isFinal()) emitter.complete();
    if (msg.isFinal()) {
        entry.emitters.clear();
        cleaner.schedule(() -> entries.remove(msg.getQueueId()), 10, TimeUnit.MINUTES);
    }
}
```

- 状态流转：`QUEUED`（register）→ `PROCESSING` → `SUCCESS` / `FAILED`。
- 防竞态：先 register 再 send；保存 `latest`，迟到的订阅者也能立刻拿到当前/最终状态。
- 测试：`src/test/.../messaging/OrderSseHubTest.java`，`OrderServiceImplTest` 新增 2 个用例。

### [1 分] 提供完整的请求与推送响应截图/录屏，展现非阻塞处理全流程

| 产物 | 内容 |
|---|---|
| `scripts/demo_async_order.sh` | curl：登录 → 加购 → `POST /api/orders`（打印响应头 + 耗时）→ `curl -N` 订阅 SSE，每行打时间戳 |
| `scripts/hw5_render_evidence.py` | 把真实文本输出渲染成 PNG（只读文本，不访问后端） |
| `hw5-evidence/01-success-flow.png` | 202 立即返回 → `PROCESSING` → 约 3s 后 `SUCCESS`（含 orderId） |
| `hw5-evidence/02-failed-flow.png` | 202 立即返回 → `FAILED`（库存不足 + 原因） |
| `hw5-evidence/03-kafka-and-console.png` | 后端日志（HTTP 线程与消费者线程分离）+ `kafka-console-consumer` 读出的订单 JSON |
| `hw5-evidence/00-full-report.png` | 以上合集 |
| `hw5-evidence/demo-output.txt`、`backend-console.log` | 截图对应的原始文本 |
| `src/main/resources/static/order-queue-demo.html` | 浏览器演示页（`EventSource`），可用于录屏 |
| `../hw5-submission.zip` | 提交包 |

**非阻塞的证据**（`demo-output.txt`）：

```
POST → HTTP/1.1 202（23:21:28）
[23:21:29] event:order-status  data:{"status":"PROCESSING",...}
[23:21:32] event:order-status  data:{"status":"SUCCESS","orderId":11,...}
```

HTTP 请求没有等待 3 秒的扣库存操作。

> ⚠️ 注意：`backend/HW5_KAFKA_SSE.md` 第 5 节写的是早期一次运行的「POST 耗时 216 ms」，而 `hw5-evidence/` 这次实测为 **527 ms**（首次请求的预热开销）。两者数据来自不同运行，提交时建议说明或统一，避免与截图不一致。

---

# 第三部分：延伸问答

## 3.1 Kafka 是什么？docker-compose 每个参数？KRaft 与 ZooKeeper

### Kafka 是什么

Kafka 是**分布式事件流平台 / 消息队列**，本质是一个**只追加、可持久化、可重复读取的日志**。

| 概念 | 含义 |
|---|---|
| Broker | Kafka 服务进程，负责存储与收发消息 |
| Topic | 消息分类，如 `order-events` |
| Partition | Topic 的分片；分区内严格有序，分区间可并行 |
| Offset | 消息在分区中的序号，消费者据此记录进度 |
| Producer | 写消息的一方（`OrderEventProducer`） |
| Consumer / Group | 读消息的一方；同组消费者分摊分区（`OrderEventConsumer`） |

典型用途：异步解耦、**削峰填谷**（促销流量先进队列，消费者按能力处理）、日志收集、流式计算。

在 hw5 中：POST 只把订单写进 `order-events` 立即返回 202，3 秒的扣库存由消费者在后台完成。

```
浏览器 ──POST──▶ Controller ──send──▶ [Kafka: order-events | 0 | 1 | 2 ...]
   ▲                │ 202 立即返回                    │
   │                ▼                                ▼ @KafkaListener 拉取
   └──── SSE ◀── OrderSseHub ◀──── publish ──── OrderEventConsumer（扣库存 3s）
```

### docker-compose 参数逐项说明

```yaml
image: apache/kafka:3.7.0      # Apache 官方镜像
container_name: bookstore-kafka
ports: ["9092:9092"]           # 容器 9092 映射到本机，Spring Boot 连 localhost:9092
```

镜像会把 `KAFKA_XXX_YYY` 环境变量转换为配置项 `xxx.yyy`。

| 参数 | 值 | 含义 |
|---|---|---|
| `KAFKA_NODE_ID` | `1` | 节点唯一 ID（KRaft 下替代 `broker.id`） |
| `KAFKA_PROCESS_ROLES` | `broker,controller` | **开启 KRaft 的关键**：同一节点兼任 broker 与 controller（combined 模式） |
| `KAFKA_LISTENERS` | `PLAINTEXT://:9092,CONTROLLER://:9093` | 实际监听端口：9092 给客户端，9093 给 controller 的 Raft 通信；主机名留空=所有网卡 |
| `KAFKA_ADVERTISED_LISTENERS` | `PLAINTEXT://localhost:9092` | broker **告诉客户端**"以后连这个地址"；必须是本机可达地址，controller 监听器不能写在这里 |
| `KAFKA_CONTROLLER_LISTENER_NAMES` | `CONTROLLER` | 指定名为 CONTROLLER 的监听器专用于 controller 通信 |
| `KAFKA_LISTENER_SECURITY_PROTOCOL_MAP` | `CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT` | 每个监听器的安全协议；都是明文，仅适合本地开发 |
| `KAFKA_CONTROLLER_QUORUM_VOTERS` | `1@localhost:9093` | Raft 投票成员 `节点ID@主机:端口`；只有自己，自己就是 leader |
| `KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR` | `1` | 内部 topic `__consumer_offsets` 的副本数；默认 3，单节点必须改为 1，否则消费组无法工作 |
| `KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR` | `1` | 内部 topic `__transaction_state` 的副本数，同上 |
| `KAFKA_TRANSACTION_STATE_LOG_MIN_ISR` | `1` | 该 topic 的最小同步副本数，默认 2，必须 ≤ 副本数 |
| `KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS` | `0` | 消费组首次分配分区前的等待，默认 3000ms；设 0 让消费者启动后立即消费 |
| `KAFKA_NUM_PARTITIONS` | `1` | 自动建 topic 的默认分区数；1 个分区 → 严格按到达顺序处理 = "排队" |

没写但需要知道：

- **CLUSTER_ID 与存储格式化**：KRaft 需先 `kafka-storage.sh format`；`apache/kafka` 镜像的启动脚本会用默认集群 ID 自动完成。
- **数据不持久**：未挂 volume，`docker compose down` 后消息丢失；需要持久化可加 `volumes` 并配置 `KAFKA_LOG_DIRS`。

### 如何开启 KRaft？为什么不需要 ZooKeeper？

- **开启方式**：配置 `KAFKA_PROCESS_ROLES`（配套 `CONTROLLER_QUORUM_VOTERS`、`CONTROLLER_LISTENER_NAMES`）即为 KRaft；不配而配 `zookeeper.connect` 才是旧模式。
- **以前为什么要 ZooKeeper**：集群元数据（broker 列表、topic/分区、分区 leader、ACL、controller 选举）都存在外部 ZooKeeper。问题：要多运维一套分布式系统；controller 故障切换需从 ZK 重新加载全部元数据，慢；限制分区数量上限。
- **KRaft（KIP-500）如何替代**：元数据写入 Kafka 内部 topic `__cluster_metadata`，controller 节点之间用 **Raft 共识协议**复制并选举 leader，broker 从 controller 拉取元数据增量。Kafka 自己管理元数据，不再依赖外部协调服务。
- **版本线**：3.3 KRaft 生产可用 → 3.5 ZooKeeper 模式废弃 → 4.0 彻底移除。

## 3.2 为什么先 register 再 send？

一句话：**消息一发出，消费者随时（在另一个线程上）可能处理它；如果 Hub 里还没有这个 queueId，推送结果会被丢掉。**

`OrderSseHub#publish()` 对未登记的 queueId 直接忽略：

```java
if (entry == null) { log.warn("收到未登记排队单的状态更新…"); return; }
```

消费者有多快？实测日志：

```
23:21:29.315 [http-nio-8080-exec-10] OrderEventProducer : 订单事件已投递 offset=0
23:21:29.317 [ntainer#0-0-C-1]       OrderEventConsumer : 消费订单事件 offset=0   ← 仅 2ms
23:21:29.329 [ntainer#0-0-C-1]       OrderSseHub        : SSE 推送 PROCESSING
```

且 `producer.send()` 内部 `.get()` 等 ack，返回时消费者很可能已经开始处理。若反过来先 send 后 register：

```
HTTP 线程                         Kafka 消费者线程
producer.send(event)  ──────────▶  拉到消息
                                   publish(PROCESSING) → entry 不存在 → 丢弃 ❌
                                   publish(SUCCESS)    → entry 不存在 → 丢弃 ❌（处理快时）
sseHub.register(qid) → put(QUEUED)  （还会覆盖成 QUEUED）
客户端 subscribe → 永远是 QUEUED，直到 5 分钟超时 ❌
```

**为什么还要 try/catch + unregister**：先登记就要处理"登记了但没发出去"（Kafka 宕机/超时）。不回滚会留下一个永远 `QUEUED`、永不清理的 entry（只有终态才安排 10 分钟清理）→ 内存泄漏。这是"先占位，失败回滚"模式。

## 3.3 Controller 与 messaging 三个类的关系

### 依赖关系

```
                    ┌────────────────────────┐
                    │  AsyncOrderController  │  (HTTP 入口)
                    └───────┬────────┬───────┘
              send(event)   │        │  register / unregister / isOwnedBy / subscribe
                            ▼        ▼
           ┌──────────────────┐   ┌──────────────┐
           │OrderEventProducer│   │ OrderSseHub  │◀──────────┐
           └────────┬─────────┘   └──────────────┘           │ publish(status)
                    │ KafkaTemplate.send                      │
                    ▼                                         │
         ═══════ Kafka topic: order-events ═══════            │
                    │ @KafkaListener 拉取                      │
                    ▼                                         │
           ┌──────────────────┐                               │
           │OrderEventConsumer│───────────────────────────────┘
           └──────────────────┘ ──▶ OrderService.createFromItems（扣库存、落库）
```

- **Producer 与 Consumer 互不引用**，只通过 Kafka topic 联系 → 解耦，理论上可拆到不同服务。
- **OrderSseHub 是两条链路唯一的交汇点**（Spring 单例）：Controller 写"登记/订阅"，Consumer 写"结果"。
- Controller 不依赖 Consumer，Consumer 也不依赖 Controller。

### 职责

| 类 | 职责 | 数据 |
|---|---|---|
| `AsyncOrderController` | HTTP 层：鉴权、读购物车、组装事件、返回 202；SSE 端点 | 生成 `OrderEvent` |
| `OrderEventProducer` | 把 `OrderEvent` 序列化为 JSON 写入 Kafka，等待确认 | `OrderEvent` → JSON |
| `OrderEventConsumer` | 拉消息、执行耗时业务、产出结果 | JSON → `OrderEvent` → `OrderStatusMessage` |
| `OrderSseHub` | 内存中的"状态 + 订阅者"中心 | 推送 `OrderStatusMessage` |

- `OrderEvent`：进 Kafka 的消息（Controller → Producer → Kafka → Consumer）
- `OrderStatusMessage`：推给前端的状态（Consumer → Hub → 浏览器）

### 线程安全（Hub 同时被 HTTP 线程和 Kafka 线程访问）

- `ConcurrentHashMap`：queueId → Entry
- `CopyOnWriteArrayList<SseEmitter>`：遍历推送时允许并发增删
- `volatile latest`：写入对其他线程立即可见
- `synchronized (entry)`："subscribe 读 latest + 加入列表"与"publish 写 latest + 遍历"互斥，避免订阅恰好发生在推送中途漏消息

## 3.4 为什么 SSE 是另一个 HTTP 请求（"线程 B"）？

客户端发了**两个独立的 HTTP 请求**：

```
请求 1：POST /api/orders              → 202 {queueId, streamUrl}，连接关闭
请求 2：GET  /api/orders/{qid}/stream → 保持打开，接收 SSE 推送
```

Tomcat 为每个请求从线程池（`http-nio-8080-exec-N`）取一个线程，所以"线程 B"准确说是"另一个请求"（甚至可能复用同一线程编号）。

为什么拆成两个请求：

- 作业要求 POST **立即返回 202**；若 POST 挂着等结果就又变成阻塞了。
- **SSE 只能用 GET**（浏览器 `EventSource` 只支持 GET + `text/event-stream`）。
- 关注点分离：断线可凭 queueId 重新订阅，处理完再订阅也能拿到结果。

线程 B 也不会一直被占用：`stream()` 返回 `SseEmitter` 后 Spring 开启 **Servlet 异步模式**，TCP 连接保持打开，Tomcat 线程立即归还线程池；之后往连接写数据的是 Kafka 消费者线程。

## 3.5 `producer.send(event)` 之后改变了什么？

**结论：`send()` 本身不改 Hub，只改了 Kafka。**

| 步骤 | 线程 | Hub `entries[qid]` | Kafka | 数据库 |
|---|---|---|---|---|
| ① register | HTTP 请求 1 | **新增** `{owner=2, latest=QUEUED, emitters=[]}` | — | — |
| ② send | HTTP 请求 1 | 不变 | `order-events` 分区 0 **追加一条**，offset=N，key=qid | — |
| ③ 返回 202 | HTTP 请求 1 | 不变 | — | **不变**（还没下单、没清购物车） |
| ④ 消费者拉到 | Kafka 线程 | 不变 | 消费组位点推进到 N+1（处理后由容器提交） | — |
| ⑤ publish(PROCESSING) | Kafka 线程 | `latest=PROCESSING`，推给现有订阅者 | — | — |
| ⑥ subscribe | HTTP 请求 2 | `emitters=[e1]`，立即推当前 `latest` | — | — |
| ⑦ sleep 3s + createFromItems | Kafka 线程 | 不变 | — | **新增**订单/订单项，**扣减**库存，**删除**已购购物车项 |
| ⑧ publish(SUCCESS) | Kafka 线程 | `latest=SUCCESS`，推送并 `complete()`，`emitters=[]`，安排 10 分钟清理 | — | — |
| ⑨ 10 分钟后 | 清理线程 | **删除** entry | — | — |

⑤ 与 ⑥ 先后不固定。**实测中 ⑤ 先于 ⑥**：`demo-output.txt` 里 SSE 收到的**第一条就是 PROCESSING，没有 QUEUED**——curl 拿到 202、解析 queueId、发起 GET 时，消费者已推过 PROCESSING，订阅时 `subscribe()` 把 `latest=PROCESSING` 作为第一条推出。这正说明了"先 register + 保存 latest"的必要性。

## 3.6 消费者怎么拿到消息？subscribe 做什么？有没有循环？

**结论**：消费者端**有一个循环**（框架提供的 `while + poll`）；`subscribe` **没有循环**，每个 GET 执行一次、几毫秒返回；之后的推送全由消费者循环驱动。

### 消费者：poll 循环

Kafka 是**拉模式**。循环的启动过程：

```
应用启动
 └─ @EnableKafka（KafkaConfig）
     └─ 扫描 @KafkaListener → OrderEventConsumer.onOrderEvent
         └─ 用 kafkaListenerContainerFactory 创建监听容器（concurrency=1）
             └─ Spring 容器启动完成后 container.start()
                 └─ 新线程 "KafkaListenerEndpointContainer#0-0-C-1"
                     ├─ 创建 KafkaConsumer，subscribe("order-events")
                     ├─ 加入消费组，分到分区 0
                     └─ 进入 poll 循环（直到应用关闭）
```

循环内部（Spring Kafka `ListenerConsumer.run()` 简化）：

```java
while (isRunning()) {
    ConsumerRecords<String,String> records = kafkaConsumer.poll(Duration.ofMillis(5000)); // 长轮询
    for (ConsumerRecord<String,String> record : records) {
        orderEventConsumer.onOrderEvent(record);   // 我们的代码
    }
    kafkaConsumer.commitSync(...);                 // 关闭了自动提交，由容器提交
}
```

| 现象 | 原因 |
|---|---|
| send 后 2ms 就消费到 | poll 是**长轮询**，线程挂在 broker 上等，新消息一到立刻返回 |
| 没订单时不空转 | 线程阻塞在 `poll()` 中 |
| 订单严格一个接一个处理 | 单线程，`sleep(3000)` 没结束不会处理下一条 = 排队 |
| 重启不重复处理 | 位点已提交，从上次位置继续 |

单条 3s 远小于默认 `max.poll.interval.ms=5 分钟`，不会被踢出消费组。

### subscribe：不循环，执行一次就返回

每次 `GET /api/orders/{qid}/stream` 在 Tomcat 线程上执行一次：

```
Tomcat 线程 → JwtAuthenticationFilter（Header 或 ?token=）→ AsyncOrderController.stream()
   → isOwnedBy 校验 → sseHub.subscribe(qid)
```

subscribe 做的事：① 创建 `SseEmitter`；② 注册完成/超时/出错回调；③ 立即推一次当前状态；④ 终态则 `complete()`，否则加入 `entry.emitters`；⑤ 返回。

> 第 ③ 步在 emitter 返回前就 `send`：此时连接还没交给 emitter，Spring 会先**缓存**这条数据，等初始化完成后写出。

返回后 Spring MVC 接手：`request.startAsync()` 开启异步、设置 `text/event-stream`、写出缓存的状态、**Tomcat 线程归还**。此后 `SseEmitter` 只是放在列表里、握着打开连接的一个对象——谁调用 `emitter.send()`，谁就能写这条连接。

### 全局：哪里有循环

| 位置 | 有循环？ | 说明 |
|---|---|---|
| Kafka 消费者 | **有**，`while + poll` | 框架提供，启动即运行到关闭 |
| `subscribe()` | **无** | 每个 GET 执行一次，只"登记订阅者" |
| `publish()` | 只有 `for` 遍历 | 由消费者循环调用，逐个推送 |
| SSE 超时 | 无 | Tomcat 定时器触发 `onTimeout` |
| 10 分钟清理 | 无 | `ScheduledExecutorService` 定时执行一次 |
| 客户端 | 有，读取循环 | 脚本里的 `while IFS= read -r line`，或浏览器内部 |

一句话：`subscribe` 是"留下联系方式"，消费者循环处理完后"按联系方式打电话"（`emitter.send`）。服务端没有任何代码在轮询"订单好了没"——这就是事件驱动推送。

## 3.7 消费者调用 `emitter.send()` 后，谁来处理？

**Spring MVC 负责把消息格式化成 SSE 文本，Tomcat 负责把字节写进 socket，全程同步发生在调用 `send()` 的 Kafka 消费者线程上。**

### 调用链

```
[Kafka 线程] OrderSseHub.send()
 └─ emitter.send(SseEmitter.event().id(..).name(..).data(msg, JSON))
     ├─ ① SseEmitter：拆成几段带类型的数据
     │      "id:…-SUCCESS\n" / "event:order-status\n" / "data:"  (text/plain)
     │      OrderStatusMessage 对象                              (application/json)
     │      "\n\n"                                               (text/plain)
     ├─ ② ResponseBodyEmitter.sendInternal()（加锁）
     │      handler 未初始化 → 先缓存；已初始化 → handler.send(...)
     ├─ ③ HttpMessageConvertingHandler（Spring MVC 内部类）
     │      text/plain       → StringHttpMessageConverter
     │      application/json → MappingJackson2HttpMessageConverter（Jackson 序列化）
     │      写完后 flush()
     └─ ④ Tomcat：ServletOutputStream → OutputBuffer → Http11OutputBuffer
            → chunked 编码 → NioEndpoint 写 socket → TCP → 客户端
```

### handler 什么时候装进 emitter

`stream()` 返回 `SseEmitter` 后：

```
DispatcherServlet
 └─ ResponseBodyEmitterReturnValueHandler   ← Spring MVC 内置，专门处理 SseEmitter 返回值
     ├─ 设置 Content-Type: text/event-stream
     ├─ WebAsyncManager → request.startAsync()
     ├─ 创建 HttpMessageConvertingHandler（包装本次 HttpServletResponse）
     └─ emitter.initialize(handler) → 写出 subscribe 里缓存的那条状态
```

### 网络上传输的内容

```
HTTP/1.1 200
Content-Type: text/event-stream
Transfer-Encoding: chunked

id:527593df-...-PROCESSING
event:order-status
data:{"queueId":"527593df-...","status":"PROCESSING",...}

id:527593df-...-SUCCESS
event:order-status
data:{"queueId":"527593df-...","status":"SUCCESS","orderId":11,...}

0                         ← chunked 结束块（complete() 时写出）
```

### `emitter.complete()` 会回到 Tomcat 线程收尾

```
[Kafka 线程] emitter.complete()
 └─ handler.complete() → DeferredResult 设置结果 → asyncContext.dispatch()（ASYNC 二次分派）
[Tomcat 线程] 以 DispatcherType.ASYNC 重新进入 Filter 链 / DispatcherServlet
 └─ Spring 收尾，写出 "0\r\n\r\n"，连接关闭
[客户端] curl 读到 EOF，while read 结束；EventSource 触发 onerror（前端代码关闭它）
```

这就是 `SecurityConfig` 要加下面这一行的原因：ASYNC 二次分派会再次经过 Spring Security，而通过 `?token=` 鉴权的请求在二次分派时已没有安全上下文，不放行就会在收尾阶段被拦截报错。

```java
.dispatcherTypeMatchers(DispatcherType.ASYNC, DispatcherType.ERROR).permitAll()
```

### 细节

| 问题 | 答案 |
|---|---|
| 写 socket 的是哪个线程？ | **Kafka 消费者线程**，同步阻塞写，flush 后返回 |
| 客户端已断开？ | Tomcat 写入抛 `IOException` → 我们的 `send()` 捕获 → `completeWithError()` → `onError` 回调移出列表 |
| 两个线程同时 send 同一个 emitter？ | 不会乱：`ResponseBodyEmitter` 内部加锁，外面还有 `synchronized(entry)` |
| 客户端网速很慢？ | 写入可能阻塞 Kafka 线程、拖慢后续订单；作业场景可接受，生产环境通常把推送交给独立线程池 |

分层总结：

- **我们的代码**：决定推什么、推给谁
- **Spring MVC**（`ResponseBodyEmitterReturnValueHandler` + `HttpMessageConvertingHandler`）：格式化成 SSE 文本，管理异步请求生命周期
- **Tomcat**：把字节写进 TCP 连接

---

## 附：hw5 新增 / 修改文件清单

新增：

- `config/KafkaConfig.java`
- `controller/AsyncOrderController.java`
- `dto/OrderEvent.java`、`dto/OrderStatusMessage.java`
- `messaging/OrderEventProducer.java`、`messaging/OrderEventConsumer.java`、`messaging/OrderSseHub.java`
- `resources/static/order-queue-demo.html`
- `kafka/docker-compose.yml`、`scripts/demo_async_order.sh`、`scripts/hw5_render_evidence.py`
- 测试：`messaging/OrderSseHubTest.java`；`OrderServiceImplTest` 新增 2 个用例
- 证据：`hw5-evidence/`

修改：

- `pom.xml`（`spring-kafka`）、`application.properties`（Kafka 配置）
- `OrderService` / `OrderServiceImpl`（新增 `createFromItems`，与 `createFromCart` 共用 `placeOrder`）
- `CartItemRepository`（新增 `deleteByUserIdAndBookIdIn`）
- `JwtAuthenticationFilter`（SSE 支持 `?token=`）、`SecurityConfig`（`/api/orders/**` 鉴权 + 放行 ASYNC/ERROR）、`GlobalExceptionHandler`
