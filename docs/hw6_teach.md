# 作业 6 讲解：订单 / 库存拆库 + Seata AT 分布式事务

> 代码目录：`hw6-seata/`（下文路径均相对于 `hw6-seata/`）
> Java 包前缀省略：`inventory-service/src/main/java/com/bookstore/inventory/` 记为 `inventory/…/`，`order-service/src/main/java/com/bookstore/order/` 记为 `order/…/`
>
> 结构：**第一部分** 全流程运行命令 → **第二部分** 作业要求与 5 个评分点的实现 → **第三部分** 延伸问答（原理补充）

---

# 第一部分：全流程运行命令

所有命令都在 `hw6-seata/` 目录下执行。环境：JDK 17+（本机 JDK 24）、Maven、MySQL 8（默认账号 `root/123`）。

## 0. 前置检查

```bash
cd /Users/zhuolifeng/work_dir/Web/hw6-seata

# 启动 MySQL（已在运行可跳过）；密码不是 123 时先 export MYSQL_PASSWORD=你的密码
brew services start mysql@8.4
MYSQL_PWD=123 mysql -uroot -e "SELECT VERSION();"

# 8091（Seata）/ 9001（库存）/ 9002（订单）端口必须空闲，无输出即空闲
lsof -i :8091 -i :9001 -i :9002

# 确认 Seata Server 发行包已就位（应看到 seata-server.jar）
ls seata-server-dist/apache-seata-2.1.0-incubating-bin/target/
```

如果 Seata Server 不存在，下载并解压：

```bash
mkdir -p seata-server-dist && cd seata-server-dist
curl -LO https://archive.apache.org/dist/incubator/seata/2.1.0/apache-seata-2.1.0-incubating-bin.tar.gz
tar xzf apache-seata-2.1.0-incubating-bin.tar.gz && cd ..
```

## 1. 初始化两个库、编译

```bash
./scripts/init-db.sh            # 在同一 MySQL 实例建 bookstore_inventory / bookstore_order，5 本书库存均为 100
mvn -q -DskipTests package      # 生成两个服务的 jar（已存在且未改代码可跳过）
mvn -q test -pl order-service   # 可选：运行 XID 透传单元测试 SeataFeignInterceptorTest
```

## 2. 启动 Seata Server + 两个服务

```bash
./scripts/start-all.sh
# 预期：
# [ok] seata-server 已监听 :8091
# [ok] inventory-service 已监听 :9001
# [ok] order-service 已监听 :9002
```

`start-all.sh` 用 nohup 后台启动三个进程，PID 写在 `logs/*.pid`，日志写在 `logs/*.log`。启动顺序是 **Seata Server → 库存服务 → 订单服务**，两个服务启动时要连 TC，所以 Seata 必须先起来。

**另开一个终端看实时日志**（演示回滚时最直观）：

```bash
cd /Users/zhuolifeng/work_dir/Web/hw6-seata
tail -f logs/order-service.log logs/inventory-service.log \
  | grep -E "订单中心|库存中心|Seata|global transaction|branch|rollback"
```

## 3A. 一键验证（推荐）

```bash
cp -r evidence evidence.bak     # 可选：verify.sh 会覆盖 evidence/ 里的文本证据，先备份
./scripts/verify.sh
# 依次运行：用例 1 正常流程 → 用例 2 异常回滚 → 对照组（无全局事务）
# 结尾应输出：===== 结果：PASS=8 FAIL=0 =====
```

`verify.sh` 会先调用 `init-db.sh` **重置数据库**，然后把输出写入：
- `evidence/verify-output.txt`：每个用例的数据库前后快照、接口响应、检查结果
- `evidence/rollback-console.log`：异常用例中三个进程里与该 XID 相关的日志

## 3B. 手动逐步演示（讲解时用）

先定义一个查看数据库的快捷函数：

```bash
q() { MYSQL_PWD=123 mysql -uroot --table -e "
  SELECT book_id,title,stock FROM bookstore_inventory.inventory;
  SELECT id,order_no,book_id,quantity,total_amount,status FROM bookstore_order.orders;
  SELECT (SELECT COUNT(*) FROM bookstore_inventory.undo_log) inv_undo,
         (SELECT COUNT(*) FROM bookstore_order.undo_log)     ord_undo;"; }

./scripts/init-db.sh >/dev/null && q     # 初始：库存都是 100，订单为空，undo_log 为 0
```

**① 正常流程**：库存扣减和订单创建同时成功

```bash
curl -s -H 'Content-Type: application/json' \
  -d '{"userId":1,"bookId":1,"quantity":2}' localhost:9002/api/orders; echo
q    # 预期：HTTP 200；book 1 库存 100→98；订单 +1；undo_log 稍后被异步清为 0
```

**② 异常流程（核心考察点）**：订单入库后抛 RuntimeException，库存自动回滚

```bash
curl -s -H 'Content-Type: application/json' \
  -d '{"userId":1,"bookId":2,"quantity":3,"simulateError":true}' localhost:9002/api/orders; echo
q    # 预期：HTTP 500；book 2 库存仍为 100；订单数不变；undo_log 为 0
```

实时日志终端会依次出现：`扣减成功 剩余库存=97` → `模拟订单入库异常` → `will be rollback` → `branch rollback success` ×2 → `rollback status: Rollbacked`。

**③ 对照组**：不开全局事务，库存无法回滚

```bash
curl -s -H 'Content-Type: application/json' \
  -d '{"userId":1,"bookId":3,"quantity":5,"simulateError":true}' localhost:9002/api/orders/no-global-tx; echo
q    # 预期：HTTP 500；book 3 库存 100→95（没有恢复）；订单数不变 → 数据不一致
```

**④ 库存不足（可选）**：库存服务返回 409，全局事务回滚，不生成订单

```bash
curl -s -H 'Content-Type: application/json' \
  -d '{"userId":1,"bookId":4,"quantity":1000}' localhost:9002/api/orders; echo
```

**也可以直接调接口查询：**

```bash
curl -s localhost:9001/api/inventory; echo
curl -s localhost:9002/api/orders; echo
```

## 4. 重新生成截图、打包

```bash
python3 scripts/render_evidence.py   # 根据最新的 verify-output.txt / rollback-console.log 生成 evidence/*.html 和 *.png
open evidence/db-before-after.png evidence/rollback-console.png evidence/verify-report.png

./scripts/package.sh                 # 生成 ../hw6-seata-submission.zip
unzip -l ../hw6-seata-submission.zip | grep -E "\.jar|target/|logs/" || echo "包内无 jar / 编译产物 / 日志"
```

> 每次重新运行 `verify.sh` 后，都要再运行 `render_evidence.py`，否则截图里的 XID 和文本证据对不上。

## 5. 停止

```bash
./scripts/stop-all.sh     # 只按 logs/*.pid 停止这三个进程，不影响其他 Java 进程
```

## 6. 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| `start-all.sh` 提示端口未监听 | 看 `logs/seata-server.log`、`logs/*-service.log`；多数是端口被占用或 MySQL 密码不对 |
| 服务日志里连不上 `127.0.0.1:8091` | Seata Server 还没启动；单独启动服务时要先起 Seata |
| 提示 `undo_log` 表不存在 | 没有执行 `./scripts/init-db.sh` |
| `Access denied for user 'root'` | `export MYSQL_USER=... MYSQL_PASSWORD=...` 后再运行脚本 |
| 截图和文本证据 XID 不一致 | 重新运行 `python3 scripts/render_evidence.py` |

---

# 第二部分：作业要求与评分点实现

## 2.1 作业要求（hw6.docx）

> 背景：订单中心和库存中心拆分为不同的库，单机事务失效，需要引入分布式事务保障数据最终一致性。
>
> - **要求 A**：搭建两套逻辑分离的数据库（可以在同一个 MySQL 实例建两个 Database 模拟），分别表示库存库和订单库。
> - **要求 B**：集成 Apache Seata（AT 模式）或使用 Saga 模式框架。
> - **要求 C**：提供一个统一下单接口，内部使用 RPC（如 OpenFeign）先去库存库扣减库存，再在订单库生成订单。
> - **要求 D（核心考察）**：在订单入库时模拟抛出 RuntimeException，验证之前已经执行成功的扣减库存操作能否自动回滚。
>
> 提交：自己编写的源码、脚本和文档压缩后上传，不要压缩整个工程，尤其不要压缩第三方 Jar 包。

## 2.2 整体架构

```
                    ┌──────────── TC：Seata Server 2.1.0（:8091，file 模式）────────────┐
                    │   ① 发 XID      ③ 登记分支1     ④ 登记分支2      ⑥ 通知两边回滚     │
                    └──────▲──────────────▲───────────────▲──────────────┬────────────┘
                           │ TM           │ RM            │ RM           │
 client ── POST /api/orders ──▶ order-service (:9002) ── ② OpenFeign + 请求头 TX_XID ──▶ inventory-service (:9001)
                           │ @GlobalTransactional                       │ UPDATE inventory SET stock=stock-?
                           │ ⑤ INSERT orders → throw RuntimeException   │ + undo_log（前/后镜像）
                           ▼                                            ▼
                MySQL: bookstore_order (orders, undo_log)     MySQL: bookstore_inventory (inventory, undo_log)
```

| Seata 组件 | 职责 | 本作业中对应 |
|---|---|---|
| **TC**（事务协调者） | 发放 XID，记录全局事务和分支状态，决定提交 / 回滚并通知各分支 | Seata Server 独立进程，`:8091`，由 `scripts/start-all.sh` 启动 |
| **TM**（事务管理者） | 开启全局事务，根据方法是否抛异常通知 TC 提交或回滚 | `order-service` 中 `@GlobalTransactional` 的 `placeOrder` |
| **RM**（资源管理者） | 执行 SQL 时写 `undo_log`，注册分支，执行二阶段提交 / 回滚 | `inventory-service` 和 `order-service`（两边都写库） |

两个微服务：

| | inventory-service（库存中心） | order-service（订单中心） |
|---|---|---|
| 端口 | 9001 | 9002 |
| 数据库 | 只连 `bookstore_inventory` | 只连 `bookstore_order` |
| Seata 角色 | RM | TM + RM |
| 接口 | `POST /api/inventory/deduct` 扣库存（供 RPC 调用）<br>`GET /api/inventory` 查库存 | `POST /api/orders` 统一下单<br>`POST /api/orders/no-global-tx` 对照组<br>`GET /api/orders` 查订单 |
| RPC 中的身份 | 被调用方 | 调用方 |

## 2.3 代码位置

```
hw6-seata/
├── pom.xml                                   # 父 POM：Spring Boot 3.2.5 / Spring Cloud 2023.0.3 / Seata 2.1.0
├── inventory-service/
│   ├── pom.xml
│   └── src/main/
│       ├── resources/application.yml         # 【B】数据源 + Seata 客户端配置（RM）
│       └── java/com/bookstore/inventory/
│           ├── InventoryApplication.java
│           ├── controller/InventoryController.java   # 【C】被 RPC 调用的接口
│           ├── service/InventoryService.java         # 扣库存 UPDATE（分支事务 1）
│           ├── config/SeataXidFilter.java            # 【B】从请求头读取 XID 并绑定
│           └── dto/DeductRequest.java, DeductResult.java
├── order-service/
│   ├── pom.xml                               # 【C】spring-cloud-starter-openfeign
│   └── src/
│       ├── main/resources/application.yml    # 【B】数据源 + Seata 客户端配置（TM+RM）+ 库存服务地址
│       ├── main/java/com/bookstore/order/
│       │   ├── OrderApplication.java         # 【C】@EnableFeignClients
│       │   ├── controller/OrderController.java       # 【C】统一下单接口、对照组接口
│       │   ├── controller/GlobalExceptionHandler.java # 异常 → HTTP 500/409
│       │   ├── service/OrderService.java             # 【B/C/D】@GlobalTransactional：先 RPC 扣库存，再写订单
│       │   ├── client/InventoryClient.java           # 【C】OpenFeign RPC 客户端
│       │   ├── config/SeataFeignInterceptor.java     # 【B】把 XID 放进 RPC 请求头
│       │   ├── repository/OrderRepository.java       # 【D】订单 INSERT 之后模拟抛 RuntimeException
│       │   └── dto/PlaceOrderRequest.java（含 simulateError）, OrderResult.java, DeductRequest.java, DeductResult.java
│       └── test/java/com/bookstore/order/config/SeataFeignInterceptorTest.java
├── sql/01_inventory_db.sql, 02_order_db.sql  # 【A】两个库 + undo_log
├── scripts/                                  # env / init-db / start-all / verify / render_evidence / stop-all / package
├── evidence/                                 # 【E】截图与日志
└── HW6_SEATA.md                              # 作业说明文档
```

**讲解时按这个顺序看 5 个核心文件**：`OrderService.java` → `InventoryClient.java` → `OrderRepository.java` → `InventoryService.java` → 两个 `application.yml` 的 `seata:` 段。

**不是我们写的、不提交的**：`seata-server-dist/`（Seata 官方发行包）、`*/target/`（编译产物）、`logs/`（运行日志）。

## 2.4 四个要求的实现

### 要求 A：两套逻辑分离的数据库

在**同一个 MySQL 实例（localhost:3306）里建两个 Database**：

| 脚本 | 库 | 表 |
|---|---|---|
| `sql/01_inventory_db.sql` | `bookstore_inventory`（库存库） | `inventory`（book_id, title, price, stock；5 本书各 100）+ `undo_log` |
| `sql/02_order_db.sql` | `bookstore_order`（订单库） | `orders`（order_no, user_id, book_id, quantity, unit_price, total_amount, status）+ `undo_log` |

- `scripts/init-db.sh` 依次导入这两个 SQL。
- 两个服务**各自只配一个数据源**：
  - `inventory-service/.../application.yml`：`jdbc:mysql://localhost:3306/bookstore_inventory`
  - `order-service/.../application.yml`：`jdbc:mysql://localhost:3306/bookstore_order`
- 订单服务拿不到库存库的连接，扣库存只能走 RPC。这和真实拆库后"一个本地事务管不到另一个库"的情况一样，所以必须用分布式事务。

### 要求 B：集成 Seata（AT 模式）

一共 6 步，全是配置和注解，**没有写一行回滚代码**：

**① 启动 TC**：`scripts/start-all.sh`

```bash
java ... -jar $SEATA_HOME/target/seata-server.jar -p 8091 -m file
```

`-m file` 表示事务状态存在本地文件，不需要额外数据库或注册中心。Seata Server 的 `conf/application.yml` 保持官方默认（`config / registry / store` 都是 `file`）。

**② 引入客户端依赖**：父 `pom.xml`

```xml
<seata.version>2.1.0</seata.version>
<artifactId>seata-spring-boot-starter</artifactId>   <!-- 两个服务都继承 -->
```

**③ 客户端配置**：两个 `application.yml` 的 `seata:` 段

```yaml
seata:
  enabled: true
  application-id: order-service            # 库存服务这里是 inventory-service
  tx-service-group: bookstore_tx_group     # 事务分组，两个服务必须相同
  enable-auto-data-source-proxy: true      # 自动把 DataSource 包装成 DataSourceProxy
  data-source-proxy-mode: AT               # 使用 AT 模式
  service:
    vgroup-mapping:
      bookstore_tx_group: default          # 事务分组 → TC 集群名
    grouplist:
      default: ${SEATA_SERVER:127.0.0.1:8091}   # TC 地址
  registry: { type: file }
  config:   { type: file }
  client:
    undo:
      log-table: undo_log
```

| 配置项 | 作用 |
|---|---|
| `tx-service-group` + `vgroup-mapping` + `grouplist` | 告诉客户端去哪里找 TC：分组 → 集群 `default` → `127.0.0.1:8091` |
| `enable-auto-data-source-proxy: true` | 给数据库连接套一层 Seata 代理，所有 SQL 都会被拦截 |
| `data-source-proxy-mode: AT` | 代理按 AT 模式工作：记录前后镜像、写 `undo_log`、注册分支 |
| `registry / config: file` | 直连方式，不依赖 Nacos 等注册中心 |
| `undo.log-table` | 回滚数据存放的表 |

**④ 每个库建 `undo_log` 表**：两个 SQL 文件末尾，Seata 官方 MySQL 表结构。

**⑤ 标注全局事务**：`order/…/service/OrderService.java`

```java
@GlobalTransactional(name = "bookstore-place-order", rollbackFor = Exception.class, timeoutMills = 60000)
public OrderResult placeOrder(PlaceOrderRequest req) { ... }
```

**⑥ 跨服务传递 XID**（没有引入 spring-cloud-alibaba，自己写了两个小类）：
- `order/…/config/SeataFeignInterceptor.java`：Feign 发请求前，把 `RootContext.getXID()` 写进请求头 `TX_XID`。
- `inventory/…/config/SeataXidFilter.java`：收到请求时读取 `TX_XID` 并 `RootContext.bind(xid)`，请求结束后 `unbind`。
- 单元测试 `SeataFeignInterceptorTest`：验证有全局事务时带上这个头，没有时不带。

### 要求 C：统一下单接口，先 RPC 扣库存，再写订单

**统一下单接口**：`order/…/controller/OrderController.java` → `POST /api/orders` → `OrderService.placeOrder`

**RPC（OpenFeign，HTTP + JSON）**：

| 步骤 | 文件 | 内容 |
|---|---|---|
| 引入依赖 | `order-service/pom.xml` | `spring-cloud-starter-openfeign` |
| 开启 Feign | `order/…/OrderApplication.java` | `@EnableFeignClients` |
| 声明客户端 | `order/…/client/InventoryClient.java` | `@FeignClient(url="${inventory-service.url}")` + `@PostMapping("/api/inventory/deduct")` |
| 服务地址 | `order-service/.../application.yml` | `inventory-service.url: http://localhost:9001`，连接超时 3s，读超时 10s |
| 被调用方 | `inventory/…/controller/InventoryController.java` | `@PostMapping("/deduct")` → `InventoryService.deduct` |

```java
@FeignClient(name = "inventory-service", url = "${inventory-service.url}")
public interface InventoryClient {
    @PostMapping("/api/inventory/deduct")
    DeductResult deduct(@RequestBody DeductRequest request);
}
```

只写接口不写实现。调用 `inventoryClient.deduct(req)` 时，Feign 自动把 `DeductRequest{bookId, quantity}` 序列化为 JSON，发出 `POST http://localhost:9001/api/inventory/deduct`，再把返回的 JSON 反序列化为 `DeductResult{bookId, title, price, quantity, remainingStock}`；返回 4xx/5xx 时抛出 `FeignException`。两边各有一份结构相同的 DTO，靠 JSON 字段名对应，彼此不依赖对方的代码。

**执行顺序：先库存库，后订单库**（`OrderService.doPlaceOrder`）：

```java
// 第一步：RPC 扣减库存 → bookstore_inventory
DeductResult deducted = inventoryClient.deduct(new DeductRequest(req.bookId(), req.quantity()));

// 第二步：用第一步返回的单价算总价，再写订单 → bookstore_order
BigDecimal total = deducted.price().multiply(BigDecimal.valueOf(req.quantity()));
orderRepository.insert(orderNo, ..., deducted.price(), total, req.shouldFail());
```

库存服务里扣减的 SQL：`UPDATE inventory SET stock = stock - ? WHERE book_id = ? AND stock >= ?`。影响 0 行时返回 409（库存不足），Feign 抛异常，全局事务回滚，不生成订单。

### 要求 D：订单入库时模拟 RuntimeException，验证库存自动回滚

**开关**：`order/…/dto/PlaceOrderRequest.java`

```java
public record PlaceOrderRequest(Long userId, Long bookId, Integer quantity, Boolean simulateError) {
    public boolean shouldFail() { return Boolean.TRUE.equals(simulateError); }
}
```

**抛出位置**：`order/…/repository/OrderRepository.java`，**在订单 INSERT 之后**

```java
jdbc.update("INSERT INTO orders (...) VALUES (...)");     // 订单已经真正写进数据库
log.info("[订单中心] 订单 INSERT 已执行 orderId={} ...");
if (simulateError) {
    log.error("[订单中心] >>> 模拟订单入库异常：即将抛出 RuntimeException ...");
    throw new RuntimeException("模拟订单入库异常：订单写库失败（orderNo=...）");
}
```

放在 INSERT 之后，是为了让出错时**两个库都已经被改过**：库存库已经是 97 并提交，订单库也多了一条。这样能证明 Seata 能把两个库都恢复。

回滚过程见下面评分点 D。

## 2.5 五个评分点

### [1 分] 成功搭建多数据源或微服务之间的 RPC 调用

- 两个独立的 Spring Boot 微服务，各连一个库（见要求 A）。
- 微服务之间用 OpenFeign RPC 调用（见要求 C）。
- 评分点写的是"多数据源**或** RPC"。我们是两个库 + 两个微服务之间的 RPC，没有在一个应用里配多个数据源。这更贴近作业背景里"订单中心和库存中心拆分"的描述。

### [1 分] 成功集成分布式事务组件（Seata 配置文件或 Saga 编排逻辑）

- 走的是"**Seata 配置文件**"这条路（AT 模式），没有写 Saga 编排逻辑；评分标准是"或"，二选一即可。
- 实现见要求 B 的 6 步：TC 启动、依赖、两个 `application.yml` 的 `seata:` 段、`undo_log` 表、`@GlobalTransactional`、XID 透传。
- 集成成功的证据（`logs/seata-server.log`）：

```
Begin new global transaction applicationId: order-service, transactionServiceGroup: bookstore_tx_group, transactionName: bookstore-place-order
Register branch successfully ... resourceId = jdbc:mysql://localhost:3306/bookstore_inventory, lockKeys = inventory:2
Register branch successfully ... resourceId = jdbc:mysql://localhost:3306/bookstore_order,     lockKeys = orders:2
Rollback global transaction successfully
```

### [1 分] 正常流程测试通过：库存扣减、订单创建同时成功

请求 `{"userId":1,"bookId":1,"quantity":2}`，执行路径：

```
TM 开启全局事务（拿到 XID）
 → ① Feign RPC：库存服务 UPDATE stock 100→98，写 undo_log，注册分支，本地提交
 → ② 订单服务 INSERT orders，写 undo_log，注册分支，本地提交
 → 方法正常返回 → TM 通知 TC 全局提交 → TC 通知各分支异步删除 undo_log
```

真实结果（`evidence/verify-output.txt` 用例 1）：
- HTTP 200：`{"orderId":1,"title":"百年孤独","quantity":2,"totalAmount":110.00,"remainingStock":98}`
- book 1 库存 **100 → 98**，订单表新增 1 条（`total_amount=110.00, status=CREATED`）

```
[PASS] 库存扣减 100 → 98
[PASS] 订单数 0 → 1
[PASS] 全局提交后 undo_log 被异步清理 (期望=0, 实际=0)
```

> 刚下完单的快照里 `bookstore_order.undo_log` 可能还剩 1 行。这是正常的：全局提交后 `undo_log` 是**异步**删除的，脚本等 2 秒后再查就是 0。

### [1 分] 异常流程测试通过：第二步抛异常时，第一步的库存修改成功回滚

请求 `{"userId":1,"bookId":2,"quantity":3,"simulateError":true}`。

**回滚过程**：

1. **异常往上抛**：`OrderRepository.insert` 抛出 `RuntimeException`，经过 `doPlaceOrder` 到达 `placeOrder` 外层。
2. **TM 捕获并决定回滚**：`@GlobalTransactional` 的拦截器作用类似：

   ```java
   tx.begin();                      // 申请 XID
   try {
       result = placeOrder(req);    // 执行业务
       tx.commit();                 // 正常结束 → 全局提交
   } catch (Exception e) {          // rollbackFor = Exception.class
       tx.rollback();               // ← 走到这里：通知 TC 全局回滚
       throw e;
   }
   ```

3. **TC 逐个通知分支回滚**：按分支注册顺序的**反向**（后进先出），先订单分支，后库存分支。
4. **每个 RM 用 `undo_log` 自动恢复**：

   | 分支 | `undo_log` 记录 | Seata 自动执行的反向操作 |
   |---|---|---|
   | 订单库 | INSERT：前镜像为空，后镜像是新插入的行 | `DELETE FROM orders WHERE id = 2` |
   | 库存库 | UPDATE：前镜像 `stock=100`，后镜像 `stock=97` | 先确认当前值还是 97（没被别人改过），再执行 `UPDATE inventory SET stock = 100 WHERE book_id = 2` |

   恢复后删除对应的 `undo_log`，向 TC 回报"分支回滚成功"。
5. **返回 500**：异常最终被 `GlobalExceptionHandler` 转成 HTTP 500。

**关键点**：库存那次扣减**早已在另一个进程、另一个库里提交**，本地事务无法撤销它。能把 97 改回 100，靠的是 Seata 根据 `undo_log` 做的**补偿式回滚**。

**为什么 `placeOrder` 上没有叠加 `@Transactional`**：
- AT 模式下订单 INSERT 以分支事务提交并写 `undo_log`，回滚由 Seata 统一负责；
- 避免 RPC 调用期间一直占着订单库连接；
- 避开 `@GlobalTransactional` 与 `@Transactional` 拦截器先后顺序的问题。

**检查结果**：

```
[PASS] 库存回滚：仍为 100（第一步扣减已撤销）
[PASS] 订单未落库：订单数仍为 1
[PASS] 回滚完成后 undo_log 已删除
```

**对照组（加分项）**：`POST /api/orders/no-global-tx` 只加本地 `@Transactional`。同样抛异常后，订单被本地事务回滚，book 3 库存却从 **100 变成 95** 没有恢复，数据不一致。两组放在一起，说明库存能回滚靠的是 Seata 全局事务。

```
[PASS] 无全局事务时库存无法回滚：100 → 95（数据不一致）
[PASS] 订单被本地事务回滚：订单数仍为 1
```

### [1 分] 提供异常发生时的控制台日志或数据库前后状态对比截图

**证据文件**（`evidence/`）：

| 文件 | 内容 |
|---|---|
| `db-before-after.png` | 异常流程中库存、订单、`undo_log` 的前后对比截图 |
| `rollback-console.png` / `rollback-console.log` | 异常流程三个进程的控制台日志（同一 XID） |
| `verify-report.png` / `verify-output.txt` | 全部用例的输出与检查结果 |

截图由 `python3 scripts/render_evidence.py` 把 `verify.sh` 的实际输出渲染成 HTML，再用本机 Chrome headless 截取。

**异常发生时的控制台日志**（精简，三个进程同一个 XID）：

```
[order]     Begin new global transaction [XID]                                ← TM 开启全局事务
[order]     [Seata] Feign 调用 /api/inventory/deduct 透传 XID                   ← RPC 带上 XID
[inventory] [Seata] 收到上游全局事务 XID，绑定到当前线程
[inventory] [库存中心] 扣减成功（一阶段已提交，undo_log 已写入）剩余库存=97       ← 第一步已提交
[inventory] branch register success, branchId:...1, lockKeys:inventory:2      ← 分支 1
[order]     branch register success, branchId:...2, lockKeys:orders:2         ← 分支 2
[order]     [订单中心] 订单 INSERT 已执行 orderId=2
[order]     [订单中心] >>> 模拟订单入库异常：即将抛出 RuntimeException           ← 异常发生
[order]     transaction XID will be rollback                                  ← TM 决定回滚
[seata]     GlobalRollbackRequest                                             ← TC 收到回滚请求
[order]     Branch Rollbacking ... bookstore_order → branch rollback success  ← 订单被删除
[inventory] Branch Rollbacking ... bookstore_inventory → branch rollback success ← 库存 97→100
[seata]     Rollback global transaction successfully
[order]     [XID] rollback status: Rollbacked
[order]     [订单中心] 下单失败，事务已回滚: 模拟订单入库异常...                  ← 返回 500
```

**数据库前后变化**：

| 时刻 | book 2 库存 | 订单表 | `undo_log`（库存库 / 订单库） |
|---|---|---|---|
| 下单前 | 100 | 1 条（用例 1 的订单） | 0 / 0 |
| 一阶段扣减后 | **97**（已提交） | 1 条 | 1 / 0 |
| 订单 INSERT 后 | 97 | **2 条** | 1 / 1 |
| 全局回滚后 | **100** | **1 条** | 0 / 0 |

> 中间两行是根据日志推出的瞬时状态。`verify.sh` 实际在"下单前"和"回滚后"各查一次，两次结果完全相同，说明数据被完整恢复。

接口返回：

```json
{"status":500,"error":"Internal Server Error","message":"模拟订单入库异常：订单写库失败（orderNo=...）"}
```

## 2.6 提交包

`./scripts/package.sh` 生成 `../hw6-seata-submission.zip`：包含源码、pom、SQL、脚本、`HW6_SEATA.md`、`evidence/` 截图和单元测试；**不含** jar、`target/`、`logs/`、`seata-server-dist/`，符合"不要压缩第三方 Jar"的要求。

---

# 第三部分：延伸问答

## Q1：AT 模式是什么？

AT（Automatic Transaction）是 Seata 默认的分布式事务模式：

> 每个服务先把本地事务直接提交，同时把"修改前后的数据"记进 `undo_log`。如果全局事务最终失败，Seata 用修改前的数据自动生成反向 SQL，把数据改回去。

"自动"指开发者**不用写回滚或补偿代码**，Seata 通过 `DataSourceProxy` 拦截 SQL 完成记录和回滚。

**一阶段**（以扣库存为例）：

```
业务 SQL：UPDATE inventory SET stock = stock - 3 WHERE book_id = 2
   ↓ Seata 代理拦截
1. 查询前镜像 → stock = 100
2. 执行业务 SQL → stock = 97
3. 查询后镜像 → stock = 97
4. 把 {前镜像 100, 后镜像 97} 写入 undo_log（和业务 SQL 在同一个本地事务里）
5. 向 TC 注册分支，申请全局锁 inventory:2
6. 本地事务提交 → 数据库里已经是 97，行锁随之释放
```

**二阶段**：

| 全局结果 | 各服务做什么 |
|---|---|
| 提交 | 只需异步删除 `undo_log` |
| 回滚 | 读 `undo_log` → 确认当前数据仍等于后镜像 → 用前镜像生成反向 SQL → 删除 `undo_log` |

**隔离性**：一阶段已经提交了，为什么其他事务不会在回滚前改掉 97？因为 TC 上持有**全局锁**（`inventory:2`），其他全局事务要改同一行必须先拿到这把锁，所以不会脏写。

**优缺点**：
- 优点：几乎不侵入业务代码，加一个注解就能用；一阶段就提交，不长时间锁行，比 XA 两阶段提交性能好。
- 限制：只能用于支持本地事务的关系型数据库，每个库都要建 `undo_log`；默认隔离级别是"读未提交"，回滚前的 97 能被普通查询读到。

## Q2：AT 和 Saga 有什么区别？为什么选 AT？

| | AT 模式 | Saga 模式 |
|---|---|---|
| 回滚怎么做 | 自动：靠 `undo_log` 前镜像生成反向 SQL | 手写：每一步都要写补偿接口 |
| 对业务代码的影响 | 加一个 `@GlobalTransactional` | 要额外写补偿逻辑和编排（状态机 JSON 或事件驱动） |
| 对参与方的要求 | 必须是支持事务的关系型数据库 | 什么都行，HTTP 接口、MQ 都可以 |
| 隔离性 | 有全局锁，不会脏写 | 没有隔离，中间状态可见 |
| 适合场景 | 短事务、都是数据库操作（如本作业） | 长流程、跨系统（如订机票 + 订酒店 + 租车） |

如果本作业改用 Saga：要写 `compensateDeduct()`（`stock = stock + quantity`），并用 Seata 状态机定义"订单失败时调用库存补偿"。

选 AT 的原因：两个参与方都是 MySQL，流程只有两步，AT 只需要配置，回滚完全自动，最能体现"第一步的修改自动回滚"。

## Q3：RPC 到底是做什么的？两个服务怎么配合？

两个服务是**两个独立运行的 Java 进程**，各自只连自己的库。用户下单的请求只发给订单服务，但订单服务碰不到库存库，所以必须**请库存服务帮忙扣库存**。

> **RPC（远程过程调用）就是"一个程序调用另一个程序里的方法"**。写起来像调用本地方法，背后其实是一次网络请求。

打个比方：订单部（order-service）接待顾客，但不能自己进仓库改账本，于是**打电话给仓库部**（inventory-service）：「《人类简史》要 3 本，帮我扣库存」。仓库部改完账本回复「扣好了，单价 68 元，还剩 97 本」。订单部拿到单价，在自己的登记本上开订单。**这个"打电话"就是 RPC**，本作业里由 OpenFeign 负责拨号、传话、接听。

**拆分前后对比**：

```java
// 拆分前（单体，如原来的 backend/）：同一进程里的普通方法调用
inventoryService.deduct(bookId, 3);

// 拆分后（hw6）：InventoryService 在另一个进程，只能走网络
inventoryClient.deduct(new DeductRequest(bookId, 3));
//   → POST http://localhost:9001/api/inventory/deduct  {"bookId":2,"quantity":3}
//   ← {"bookId":2,"title":"人类简史","price":68.00,"quantity":3,"remainingStock":97}
```

**一次下单的配合过程**：

```
 用户 ① POST :9002/api/orders {"bookId":2,"quantity":3}
  ▼
┌──────────────── order-service (9002) ────────────────┐
│ ② 向 Seata 申请全局事务编号 XID                         │
│ ③ inventoryClient.deduct(bookId=2, qty=3)            │
│      │ RPC：HTTP POST /api/inventory/deduct           │
│      │ 请求体 {"bookId":2,"quantity":3}，请求头 TX_XID  │
│      ▼                                               │
│   ┌──────────── inventory-service (9001) ─────────┐  │
│   │ ④ 读取 XID：知道自己在帮哪个事务干活               │  │
│   │ ⑤ UPDATE 库存库：stock 100 → 97                 │  │
│   │ ⑥ 返回 {"price":68, "remainingStock":97}        │  │
│   └───────────────────────────────────────────────┘  │
│ ⑦ 用返回的单价算总价 3 × 68 = 204                       │
│ ⑧ INSERT 订单库：新增一条订单                             │
│ ⑨ 返回下单结果给用户                                     │
└───────────────────────────────────────────────────────┘
```

**RPC 在这里传了两样东西**：
1. **业务数据**：发过去"哪本书、扣几本"，拿回来"单价、剩余库存"，用来完成下单。
2. **全局事务编号 XID**（请求头 `TX_XID`），用来**回滚**：库存服务收到 XID 后告诉 Seata「我刚扣的库存属于这个事务」。订单写入出错时，Seata 就知道要通知库存服务把 97 改回 100。如果不带 XID，库存服务会把扣减当成一次独立操作，对照组 `/no-global-tx` 演示的就是这种情况。

> 一句话：**RPC 是两个独立服务之间"打电话"的方式。订单服务通过 RPC 请库存服务扣库存，拿到结果后再写自己的订单；通话时顺带交出 XID，出错时 Seata 能找到对方一起回滚。**

## Q4：为什么先扣库存、再写订单？回滚顺序又是怎样？

**先扣库存的原因**：
1. 订单需要库存服务返回的单价来计算 `unit_price` 和 `total_amount`；
2. 库存是稀缺资源，先扣减就是先占住库存，不足时直接返回 409，不会生成订单；
3. 作业原文要求"先去库存库扣减库存，再在订单库生成订单"。这样第一步已经在另一个库提交了，才能体现"第二步失败、第一步自动回滚"。

**真实时序**（异常用例日志时间戳）：

```
.733 [TC/order]  Begin global transaction → XID
.734 [order]     Feign 调用 /api/inventory/deduct，带上 XID
.744 [inventory] ① UPDATE bookstore_inventory → stock 100→97，本地提交
.745 [TC]        注册分支 1（bookstore_inventory）
              ── RPC 返回 {price, remainingStock=97} ──
.755 [TC]        注册分支 2（bookstore_order）
.757 [order]     ② INSERT bookstore_order.orders → 抛 RuntimeException
.758 [order]     will be rollback
.782 [order]     回滚分支 2（bookstore_order）    ← 先撤销订单
.809 [inventory] 回滚分支 1（bookstore_inventory）← 再恢复库存
.811 [TC]        Rollback global transaction successfully
```

**回滚顺序和执行顺序相反**：先回滚后注册的订单分支，再回滚先注册的库存分支，类似栈的后进先出。

## Q5：为什么单独建 `hw6-seata/` 目录，而不是改 `backend/`？

- `backend/` 是一个单体应用，只连一个库。要满足"拆两个库 + RPC"，得把它拆成两个服务、改数据源、接入 Seata 代理，改动大，还可能影响 hw5、hw7 等已经完成的作业。
- 单独做成两个小服务，代码只围绕"扣库存 → 下订单 → 异常回滚"这一条链路，评分点清楚，打包也只需要这个目录。
- 表结构和数据沿用书店场景（`bookstore_*` 库、书名库存），业务和原项目一致，但不依赖原项目代码。
- `solve hw6` 提交（f61271d）中，除了 Word 临时锁文件 `~$hw6.docx` 和提交包，所有文件都在 `hw6-seata/` 下，`backend/` 没有改动。

## Q6：配置文件都在哪里？

| 文件 | 内容 |
|---|---|
| `inventory-service/src/main/resources/application.yml` | 端口 9001，数据源 `bookstore_inventory`，Seata 客户端（`application-id: inventory-service`，RM） |
| `order-service/src/main/resources/application.yml` | 端口 9002，数据源 `bookstore_order`，Seata 客户端（`application-id: order-service`，TM+RM），`inventory-service.url`，Feign 超时 |
| `seata-server-dist/apache-seata-2.1.0-incubating-bin/conf/application.yml` | Seata Server 自己的配置（官方默认，file 模式，不提交） |
| `scripts/env.sh` | 脚本公共变量：MySQL 账号、Seata 路径、服务地址 |

## Q7：库存不足或库存服务挂了会怎样？

- **库存不足**：库存服务 `UPDATE ... AND stock >= ?` 影响 0 行，抛 `ResponseStatusException(409)`。Feign 收到 409 抛 `FeignException`，全局事务回滚，`GlobalExceptionHandler` 返回 409。
- **库存服务不可达**：Feign 连接超时（3s）抛异常，全局事务回滚；因为还没写订单，不会产生脏数据。`GlobalExceptionHandler` 对非 4xx 的 Feign 异常返回 502。

## Q8：提交前检查清单

- [ ] `./scripts/verify.sh` 结果为 `PASS=8 FAIL=0`
- [ ] 重新运行过 `python3 scripts/render_evidence.py`，截图里的 XID 和 `rollback-console.log` 一致
- [ ] `./scripts/package.sh` 重新打包，`unzip -l` 确认没有 jar / `target/` / `logs/`
- [ ] `HW6_SEATA.md` 已包含需求对照、架构、运行步骤、验证结果
