# 作业 8 讲解：MySQL 库表设计（反范式）+ 10 万数据 + 复合索引 EXPLAIN

> 代码目录：`hw8-mysql/`（下文路径若无特别说明均相对于 `hw8-mysql/`）
> 后端同步改造在 `backend/`，Java 包前缀 `src/main/java/com/bookstore/` 记为 `…/`
>
> 结构：**第一部分** 全流程运行命令 → **第二部分** 作业要求与 5 个评分点的实现 → **第三部分** 延伸问答（原理补充）

---

# 第一部分：全流程运行命令

环境：MySQL 8.4.9（Homebrew，账号 `root/123`），InnoDB，utf8mb4。截图步骤额外需要 `python3` 和 Google Chrome。

> hw8 使用**独立库 `bookstore_hw8`**，和业务后端用的库 `bookstore` 在同一个 MySQL 实例上，互不影响。
> `01_schema.sql` 第一行是 `DROP DATABASE IF EXISTS bookstore_hw8`，只会删除并重建 hw8 库，**不会动 `bookstore`**。

## 0. 前置检查

```bash
mysql --version                      # 预期：mysql  Ver 8.4.9 for macos14.8 on arm64 (Homebrew)
brew services list | grep mysql      # 预期：mysql  started

# 没启动就启动
brew services start mysql

# 如果连 MySQL 都没装
brew install mysql
brew services start mysql
mysql_secure_installation            # 设置 root 密码

# 检查 hw8 库是否已经存在、数据是否已灌好
mysql -uroot -p -e "SHOW DATABASES LIKE 'bookstore_hw8';"
mysql -uroot -p bookstore_hw8 -e "SHOW TABLES; SELECT COUNT(*) FROM books;"
# 没输出 / 报 Unknown database → 执行第 1 步建库
# books 有 100000 行            → 已建好，可以直接跳到第 3 步演示
```

## 1A. 一键执行（推荐）

```bash
cd /Users/zhuolifeng/work_dir/Web/hw8-mysql
MYSQL_USER=root MYSQL_PASSWORD=123 ./scripts/run_all.sh
```

脚本流程：建库建表 → 灌数据（约 3 秒）→ **建索引前** EXPLAIN → 建复合索引 → **建索引后** EXPLAIN（主查询 / 覆盖索引 / 排序分页 / 最左前缀反例）→ EXPLAIN ANALYZE → 反范式对比 → 生成截图。

产物：
- `evidence/explain-output.txt`：全部 SQL 的真实原始输出
- `evidence/00~04-*.png`：截图（由 `scripts/render_evidence.py` 读取上面的输出，渲染成 HTML 后用 Chrome headless 截图）

> 没有 Chrome 时脚本会在最后的截图步骤报错退出，但**此时库、表、数据、索引都已经建好**，不影响第 3 步的手动演示。

## 1B. 手动逐个执行（讲解时用，必须按 01 → 02 → 03 顺序）

```bash
cd /Users/zhuolifeng/work_dir/Web/hw8-mysql

# ① 建库建表：users / books / orders / order_items
mysql -uroot -p --default-character-set=utf8mb4 < sql/01_schema.sql

# ② 灌数据：10 万本书 + 1000 用户 + 1 万订单（2 万条详情），约 3 秒
mysql -uroot -p --default-character-set=utf8mb4 < sql/02_seed.sql

# ②.5 （可选）建索引前先看一次执行计划 → type=ALL, key=NULL
mysql -uroot -p --default-character-set=utf8mb4 -t bookstore_hw8 \
  -e "EXPLAIN SELECT * FROM books WHERE category='科幻' AND price BETWEEN 50 AND 100;"

# ③ 建复合索引 idx_category_price(category, price)
mysql -uroot -p --default-character-set=utf8mb4 < sql/03_index.sql

# ④ 执行全部 EXPLAIN
mysql -uroot -p --default-character-set=utf8mb4 -t < sql/04_explain.sql
```

> **一定要加 `--default-character-set=utf8mb4`**，否则 `'科幻'` 可能乱码，查不到数据。

## 2. 验证环境搭好

```bash
mysql -uroot -p --default-character-set=utf8mb4 -t bookstore_hw8 -e "
SELECT (SELECT COUNT(*) FROM books) AS books, (SELECT COUNT(*) FROM users) AS users,
       (SELECT COUNT(*) FROM orders) AS orders, (SELECT COUNT(*) FROM order_items) AS order_items;
SELECT category, COUNT(*) AS cnt, MIN(price), MAX(price) FROM books GROUP BY category;
SHOW INDEX FROM books WHERE Key_name = 'idx_category_price';"
```

预期：

```
| books  | users | orders | order_items |
| 100000 |  1000 |  10000 |       20000 |

10 个类别，每类 10000 本，价格 10.00 ~ 200.00

| Key_name           | Seq_in_index | Column_name | Cardinality | Index_type |
| idx_category_price |            1 | category    |           9 | BTREE      |
| idx_category_price |            2 | price       |       97115 | BTREE      |
```

## 3. ⭐ 手动逐步演示 EXPLAIN（截图用，第 4、5 分）

```bash
mysql -uroot -p --default-character-set=utf8mb4 bookstore_hw8
```

进入 mysql 后依次粘贴：

```sql
-- ① 复合索引结构：两列 category、price，BTREE
SHOW INDEX FROM books WHERE Key_name = 'idx_category_price';

-- ② 模拟“建索引前”：type=ALL, key=NULL, rows≈98704, Extra=Using where（全表扫描）
EXPLAIN SELECT * FROM books IGNORE INDEX (idx_category_price)
WHERE category = '科幻' AND price BETWEEN 50 AND 100;

-- ③ ⭐ 作业主查询：type=range, key=idx_category_price, key_len=135, rows=2609,
--    Extra=Using index condition（索引条件下推，满足条件的才回表）
EXPLAIN SELECT * FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;

-- ④ ⭐ 覆盖索引：Extra=Using where; Using index（完全不回表）
EXPLAIN SELECT id, category, price FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;

-- ⑤ 多查一个 title：变回 Using index condition（title 不在索引里，需要回表）
EXPLAIN SELECT id, title FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;

-- ⑥ COUNT(*)：Using where; Using index（只数个数，不回表）
EXPLAIN SELECT COUNT(*) FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;

-- ⑦ 排序分页：Extra 仍是 Using index condition，没有 Using filesort（索引本身按 price 有序）
EXPLAIN SELECT * FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100 ORDER BY price LIMIT 20;

-- ⑧ 按主键查：type=const, key=PRIMARY（主键索引叶子节点就是整行，不存在回表）
EXPLAIN SELECT * FROM books WHERE id = 12345;

-- ⑨ 反例：跳过最左列 category → type=ALL, key=NULL，索引失效
EXPLAIN SELECT * FROM books WHERE price BETWEEN 50 AND 100;

-- ⑩ 实际耗时：回表 vs 不回表 vs 全表扫描（各执行两次，看第二次，避免冷缓存影响）
EXPLAIN ANALYZE SELECT * FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;
EXPLAIN ANALYZE SELECT id, category, price FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;
EXPLAIN ANALYZE SELECT * FROM books IGNORE INDEX (idx_category_price)
WHERE category = '科幻' AND price BETWEEN 50 AND 100;

-- ⑪ 反范式收益：范式化 3 表 JOIN → Using temporary; Using filesort
EXPLAIN SELECT o.order_no, u.nickname, SUM(i.quantity) AS item_count,
               GROUP_CONCAT(i.book_title) AS titles, o.total_amount, o.created_at
FROM orders o JOIN users u ON u.id = o.user_id JOIN order_items i ON i.order_id = o.id
WHERE o.user_id = 42 GROUP BY o.id ORDER BY o.created_at DESC LIMIT 10;

-- ⑫ 反范式写法：单表 type=ref, Extra=Backward index scan，无临时表、无 filesort
EXPLAIN SELECT order_no, user_nickname, item_count, book_snapshot, total_amount, created_at
FROM orders WHERE user_id = 42 ORDER BY created_at DESC LIMIT 10;

-- ⑬ 看一条订单里冗余存的内容
SELECT order_no, user_nickname, item_count, book_snapshot, total_amount
FROM orders WHERE user_id = 42 ORDER BY created_at DESC LIMIT 1\G
```

> 在终端里执行 ②③④ 后直接截图，就是最直观的“原始终端 EXPLAIN 截图”，可作为第 4 分的补充证据。

## 4. 后端反范式字段验证（可选）

```bash
cd /Users/zhuolifeng/work_dir/Web/backend
# 单元测试：断言下单时写入了冗余的昵称、件数、图书快照 JSON
mvn -q test -Dtest=OrderServiceImplTest#testCreateOrderDenormalizedFields

# 业务库 bookstore 的 orders 表已有三列冗余字段
mysql -uroot -p bookstore -e "SHOW COLUMNS FROM orders WHERE Field IN ('user_nickname','item_count','book_snapshot');"

# 启动后端并真实下单后，查看最新一单
mysql -uroot -p --default-character-set=utf8mb4 bookstore \
  -e "SELECT order_no, user_nickname, item_count, book_snapshot, total_amount FROM orders ORDER BY id DESC LIMIT 1\G"
```

## 5. 打包提交

```bash
cd /Users/zhuolifeng/work_dir/Web
rm -f hw8-submission.zip
zip -r hw8-submission.zip hw8-mysql \
  backend/src/main/java/com/bookstore/entity/Order.java \
  backend/src/main/java/com/bookstore/dto/OrderDto.java \
  backend/src/main/java/com/bookstore/service/impl/OrderServiceImpl.java \
  backend/src/main/resources/schema.sql \
  backend/src/test/java/com/bookstore/service/impl/OrderServiceImplTest.java \
  -x '*.DS_Store'
unzip -l hw8-submission.zip
```

只包含自己写的源码、脚本、文档和截图，**不包含整个工程和第三方 Jar**（作业要求）。

## 6. 清理（可选）

```bash
mysql -uroot -p -e "DROP DATABASE IF EXISTS bookstore_hw8;"   # 只删 hw8 库
```

## 7. 常见报错

| 报错 | 原因 | 解决 |
|---|---|---|
| `Can't connect to local MySQL server` | MySQL 没启动 | `brew services start mysql` |
| `Access denied for user 'root'` | 密码不对 | 用 `-p` 后手动输入正确密码 |
| `Unknown database 'bookstore_hw8'` | 没执行 01 | 先执行 `sql/01_schema.sql` |
| `Table 'books' doesn't exist` | 跳过了 01 | 按 01 → 02 → 03 顺序执行 |
| `Duplicate key name 'idx_category_price'` | 03 重复执行，索引已存在 | 可以忽略；或从 01 重新开始 |
| `Recursive query aborted after 1001 iterations` | 单独执行了 02 的部分语句，漏了 `SET SESSION cte_max_recursion_depth` | 用 `< sql/02_seed.sql` 执行整个文件 |
| EXPLAIN 显示 `rows=0` / 查不到数据 | 中文乱码 | 加 `--default-character-set=utf8mb4` |
| `run_all.sh` 最后报 Chrome 相关错误 | 没装 Chrome，截图失败 | 数据已建好；可手动在终端截图 |

---

# 第二部分：作业要求与评分点实现

## 2.1 作业要求（作业8.docx）

背景：书店系统的商品、用户、订单库表需要进行性能优化。

- **要求 A**：提交一份关系型数据库（MySQL）的建表 DDL，包含：用户表、图书表、订单主表、订单详情表。
- **要求 B**：在设计中体现反范式化思想，例如在“订单主表”中冗余存储“用户昵称”和“图书快照信息”，说明这样设计的原因（用空间换时间）。
- **要求 C**：向图书表插入 10 万条模拟数据。创建一个复合索引（例如按 category 和 price），使用 EXPLAIN 分析一条查询语句（如：查询某个类别下价格在 50-100 之间的书），截图并解释执行计划中的 type、key、Extra（需出现 `Using index condition` 或 `Using index`）。
- **提交要求**：只压缩自己写的源码、脚本和文档，不要压缩整个工程，尤其不要压缩第三方 Jar 包。

评分标准（共 5 分）：

| 评分项 | 内容 | 对应要求 |
|---|---|---|
| **A** [1分] | 建表语句合理，正确设置了主键、数据类型 | 要求 A |
| **B** [1分] | 明确指出了反范式化冗余字段，并给出了合理的业务解释 | 要求 B |
| **C** [1分] | 正确创建了用于测试的复合索引 | 要求 C |
| **D** [1分] | 提交了 EXPLAIN 的执行计划截图 | 要求 C |
| **E** [1分] | 对执行计划的各项关键指标进行了解释，说明了索引是否生效 | 要求 C |

## 2.2 文件结构与每个文件的作用

```
hw8-mysql/
├── HW8_MYSQL.md                 # 作业说明文档（提交用）
├── sql/
│   ├── 01_schema.sql            # DDL：建库建表（主键、数据类型、反范式字段都在这里）
│   ├── 02_seed.sql              # DML：灌模拟数据（10 万图书 / 1000 用户 / 1 万订单）
│   ├── 03_index.sql             # DDL：建复合索引 idx_category_price(category, price)
│   └── 04_explain.sql           # 全部 EXPLAIN / EXPLAIN ANALYZE 语句
├── scripts/
│   ├── run_all.sh               # 一键执行全流程并记录输出
│   └── render_evidence.py       # 把真实输出渲染为 HTML，用 Chrome headless 截图
└── evidence/
    ├── explain-output.txt       # 全部 SQL 的原始输出（2026-11-24，MySQL 8.4.9）
    ├── 00-full-report.png       # 汇总长图
    ├── 01-explain-before-after.png          # ⭐ 主截图：建索引前后对比
    ├── 02-explain-covering-order-leftmost.png  # 覆盖索引 / 排序分页 / 最左前缀反例
    ├── 03-explain-analyze.png               # 实际耗时
    ├── 04-denormalization.png               # 反范式对比
    └── app-order-denormalized.txt           # 后端真实下单后的冗余字段记录
```

| 文件 | SQL 类别 | 作用 | 是否定义主键 |
|---|---|---|---|
| `01_schema.sql` | DDL | 删除并重建 `bookstore_hw8`，创建 4 张表 | **是**，4 张表的主键都在这里 |
| `02_seed.sql` | DML | 生成模拟数据，并回填订单主表的冗余字段 | 否（`AUTO_INCREMENT` 自动生成；`orders` 显式写 `id = n`） |
| `03_index.sql` | DDL | 建复合索引 + `ANALYZE TABLE` + `SHOW INDEX` | 否（二级索引叶子节点自动带主键） |
| `04_explain.sql` | DQL | 7 组 EXPLAIN 分析 | 否 |

> 复合索引**没有写在建表语句里**，而是单独放在 `03_index.sql`，这样 `run_all.sh` 能按“建索引前 EXPLAIN → 建索引 → 建索引后 EXPLAIN”的顺序得到前后对比。

---

## 2.3 评分项 A：建表语句合理，主键、数据类型正确

实现：`sql/01_schema.sql`

### 主键设计

4 张表统一使用：

```sql
id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
PRIMARY KEY (id)
```

- **自增**：新行的 id 总比旧的大，永远追加到 B+ 树最右边，不会在中间插入导致页分裂，写入快。
- **BIGINT（8 字节）**：容量足够；每个二级索引叶子节点都存一份主键，短主键更省空间（对比 36 字节的 UUID 字符串）。
- **UNSIGNED**：id 不会为负，去掉符号位后范围翻倍。
- **无业务含义**：不用 ISBN、用户名当主键，因为业务值可能修改，主键一改，所有引用它的地方都要跟着改。业务上要求唯一的字段改用 `UNIQUE KEY` 约束。

### 唯一约束

| 表 | 唯一键 | 作用 |
|---|---|---|
| users | `uk_users_username (username)`、`uk_users_email (email)` | 用户名、邮箱不可重复 |
| books | `uk_books_isbn (isbn)` | ISBN 不可重复 |
| orders | `uk_orders_no (order_no)` | 业务单号不可重复 |

### 数据类型

**users（用户表）**

| 字段 | 类型 | 理由 |
|---|---|---|
| id | BIGINT UNSIGNED | **主键** |
| username | VARCHAR(64) | 唯一 |
| password_hash | CHAR(60) | BCrypt 哈希固定 60 位，用定长 |
| nickname | VARCHAR(64) | 会被冗余到 `orders.user_nickname` |
| email | VARCHAR(128) | 唯一，允许 NULL |
| phone | VARCHAR(20) | 用字符串：可能有前导 0、`+` 号 |
| role | ENUM('USER','ADMIN') | 取值固定 |
| enabled | TINYINT(1) | 布尔 |
| created_at / updated_at | DATETIME | `updated_at` 带 `ON UPDATE CURRENT_TIMESTAMP` |

**books（图书表）**

| 字段 | 类型 | 理由 |
|---|---|---|
| id | BIGINT UNSIGNED | **主键** |
| isbn | VARCHAR(17) | 唯一；ISBN-13 含连字符最长 17 位 |
| title / author / publisher | VARCHAR(255 / 128 / 128) | |
| category | VARCHAR(32) | 复合索引第 1 列 |
| price / original_price | **DECIMAL(10,2)** | 金额用定点数，避免浮点误差；复合索引第 2 列 |
| publish_date | DATE | |
| stock / sales | INT UNSIGNED | 不会为负 |
| rating | DECIMAL(2,1) | 0.0 ~ 5.0 |
| cover_img | VARCHAR(255) | |
| description | TEXT | 长文本 |
| status | TINYINT | 1 上架 / 0 下架 |

**orders（订单主表）**

| 字段 | 类型 | 理由 |
|---|---|---|
| id | BIGINT UNSIGNED | **主键** |
| order_no | CHAR(20) | 业务单号定长，唯一 |
| user_id | BIGINT UNSIGNED | 逻辑外键 → users.id |
| user_nickname | VARCHAR(64) | 【冗余】 |
| item_count | INT UNSIGNED | 【冗余】 |
| book_snapshot | **JSON** | 【冗余】图书快照数组 |
| total_amount | DECIMAL(10,2) | |
| status | ENUM('PENDING','PAID','SHIPPED','COMPLETED','CANCELLED') | |
| receiver / phone / address | VARCHAR | |
| created_at / updated_at | DATETIME | 另建 `idx_orders_user_created (user_id, created_at)` 用于“我的订单”分页 |

**order_items（订单详情表）**

| 字段 | 类型 | 理由 |
|---|---|---|
| id | BIGINT UNSIGNED | **主键** |
| order_id / book_id | BIGINT UNSIGNED | 逻辑外键，各自建索引 `idx_items_order`、`idx_items_book` |
| book_title / book_author / book_isbn / cover_img | VARCHAR | 【冗余快照】 |
| unit_price / subtotal | DECIMAL(10,2) | 成交单价、小计 |
| quantity | INT UNSIGNED | |

### 其他设计点

- **引擎与字符集**：`ENGINE=InnoDB`（支持事务、行锁、聚簇索引），库字符集 `utf8mb4`（完整支持中文和 emoji）。
- **不建物理外键**：高并发 OLTP 场景下，外键带来额外的加锁和级联检查开销，引用完整性由应用层保证；但所有逻辑外键列（`user_id`、`order_id`、`book_id`）都建了索引，保证关联查询快。

---

## 2.4 评分项 B：反范式冗余字段 + 业务解释

### 范式化 vs 反范式化

- **范式化**：同一份信息只存一次，其他地方用 id 引用。订单只存 `user_id`、`book_id`，昵称、书名、价格要 JOIN 原表才能拿到。好处是不冗余、改一处处处生效；坏处是读的时候必须 JOIN 多张表。
- **反范式化（Denormalization）**：有意把别的表的数据**复制一份**存到当前表，读的时候不再 JOIN。本质是**用空间换时间**。

### 实现：冗余了哪些字段

**`orders`（订单主表）**，见 `sql/01_schema.sql`：

```sql
user_id        BIGINT UNSIGNED  NOT NULL,                -- 范式化本来只需要这个
-- ↓↓↓ 反范式冗余字段（空间换时间）↓↓↓
user_nickname  VARCHAR(64)  NOT NULL   COMMENT '【冗余】下单时用户昵称，订单列表/后台无需 JOIN users',
item_count     INT UNSIGNED NOT NULL   COMMENT '【冗余】商品总件数，列表无需 SUM(order_items.quantity)',
book_snapshot  JSON         NOT NULL   COMMENT '【冗余】图书快照 [{bookId,title,cover,price,qty}]',
```

| 冗余字段 | 原本来自 | 省掉了什么 |
|---|---|---|
| `user_nickname` | `users.nickname` | `JOIN users` |
| `item_count` | `SUM(order_items.quantity)` | `JOIN order_items` + `GROUP BY` |
| `book_snapshot` (JSON) | `order_items` + `books` | `JOIN order_items` + `JOIN books` |

`book_snapshot` 实际内容：

```json
[{"bookId": 3, "title": "活着", "cover": "/images/to-live.jpg", "price": 3.0, "qty": 1},
 {"bookId": 2, "title": "人类简史：从动物到上帝", "cover": "/images/sapiens.jpg", "price": 68.0, "qty": 2}]
```

**`order_items`（订单详情表）**：冗余 `book_title / book_author / book_isbn / cover_img / unit_price`，都是下单时刻从 `books` 复制的快照。

### 数据生成时如何体现（`02_seed.sql`）

按真实下单顺序：
1. 插入 `orders`，`user_nickname` 在这一刻从 `users` 复制；`item_count`、`book_snapshot` 先填占位值 `0`、`JSON_ARRAY()`；
2. 插入 `order_items`，书名、作者、ISBN、封面、成交单价从 `books` 复制；
3. 按订单 `GROUP BY` 汇总详情，用 `JSON_ARRAYAGG(JSON_OBJECT(...))` 生成快照，`UPDATE` 回填 `orders.item_count / total_amount / book_snapshot`。

聚合只在写入时做一次并存下来，以后读订单列表就不用每次聚合。

### 后端同步落地（`backend/`）

| 文件 | 改动 |
|---|---|
| `…/entity/Order.java` | 新增 `userNickname`、`itemCount`、`bookSnapshot`（json 列） |
| `…/service/impl/OrderServiceImpl.java` | `placeOrder` 中与保存订单**同一个事务**写入：昵称（为空则取用户名）、件数合计、图书快照 JSON（`buildBookSnapshot`） |
| `…/dto/OrderDto.java` | 对外返回三个字段，`bookSnapshot` 用 `@JsonRawValue` 原样输出为 JSON 数组 |
| `src/main/resources/schema.sql` | 业务库 `orders` 表新增三列 |
| `src/test/.../OrderServiceImplTest.java` | `testCreateOrderDenormalizedFields`：断言冗余字段正确 |

核心代码：

```java
// hw8 反范式：冗余用户昵称、商品件数、图书快照，订单列表无需 JOIN users / order_item
order.setUserNickname(userRepository.findById(userId)
        .map(u -> u.getNickname() != null && !u.getNickname().isBlank() ? u.getNickname() : u.getUsername())
        .orElse(null));
order.setItemCount(items.stream().mapToInt(OrderItem::getQuantity).sum());
order.setBookSnapshot(buildBookSnapshot(items));
Order saved = orderRepository.save(order);
```

真实下单后的记录（`evidence/app-order-denormalized.txt`）：

```
user_nickname: 反范式测试员
   item_count: 3
book_snapshot: [{"qty": 1, "cover": "/images/to-live.jpg", "price": 3.0, "title": "活着", "bookId": 3},
                {"qty": 2, "cover": "/images/sapiens.jpg", "price": 68.0, "title": "人类简史：从动物到上帝", "bookId": 2}]
 total_amount: 139.00
```

### 为什么这样设计（业务解释，得分关键）

**理由 1：性能。订单是“写一次、读很多次”的数据。**
一个订单只在下单时写一次，之后用户反复查看“我的订单”、管理员反复查看订单管理。把 JOIN 的成本挪到写入那一刻只做一次，之后每次读都省掉。

`evidence/04-denormalization.png` 的实际 EXPLAIN 对比：

范式化写法（3 表 JOIN + GROUP BY）：

```
| table | type  | key                     | Extra                           |
| u     | const | PRIMARY                 | Using temporary; Using filesort |
| o     | ref   | idx_orders_user_created | NULL                            |
| i     | ref   | idx_items_order         | NULL                            |
```

出现 **`Using temporary; Using filesort`**：需要临时表分组，还要额外排序。

反范式写法（单表）：

```
| table  | type | key                     | Extra               |
| orders | ref  | idx_orders_user_created | Backward index scan |
```

单表，沿索引 `(user_id, created_at)` 倒序扫描直接得到有序结果，**无 JOIN、无临时表、无 filesort**。

**理由 2：业务正确性。订单必须保存“下单那一刻”的信息。**
- 用户改昵称：历史订单应显示下单时的名字；
- 图书涨价：历史订单和发票必须是**成交价**，JOIN `books.price` 拿到的是现价，是错的；
- 图书改名、下架删除：范式化 JOIN 不到，历史订单会缺数据；快照照常显示。

**理由 3：代价很小。**

| 代价 | 分析 |
|---|---|
| 空间 | 每单多约 64B 昵称 + 约 200B JSON，1 万单约 2.6MB，可忽略 |
| 写入 | 只在下单时写一次，与订单在同一事务内，几乎无额外开销 |
| 一致性 | 反范式最怕“改了原表，冗余没同步”。但这些字段**本来就是快照，不需要同步**，不存在更新异常 |

> 什么时候**不适合**反范式：需要与原表实时一致的数据，如库存、余额。订单快照写入后就固定不变，最适合反范式。

---

## 2.5 评分项 C：正确创建复合索引

### 前置：10 万条数据（`02_seed.sql`）

用递归 CTE 生成序号 1 ~ 100000，再 `INSERT ... SELECT` 一条语句插完（约 3 秒）：

```sql
SET SESSION cte_max_recursion_depth = 200000;   -- 默认只允许递归 1000 层
INSERT INTO books (isbn, title, author, category, ..., price, ...)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 100000
)
SELECT CONCAT('978-7-', LPAD(n, 8, '0')),                         -- ISBN 唯一
       ...,
       ELT(1 + n % 10, '文学小说','科幻','历史',...,'旅行'),       -- 10 类轮流，每类正好 1 万本
       ...,
       ROUND(10 + RAND(n) * 190, 2) AS price,                     -- 10.00 ~ 200.00 均匀分布
       ...
FROM seq;
```

- `RAND(n)` 带种子：同一个 n 永远得到同一个随机数，每次重跑数据完全一样，EXPLAIN 结果可复现（“科幻类 50~100 元正好 2,609 本”每次都成立）。
- 结束时 `ANALYZE TABLE` 更新统计信息，让优化器估算准确。

### 建索引（`03_index.sql`）

```sql
CREATE INDEX idx_category_price ON books (category, price);
ANALYZE TABLE books;
SHOW INDEX FROM books;
```

### 列顺序的理由：等值列在前，范围列在后（最左前缀原则）

查询条件 `category = '科幻' AND price BETWEEN 50 AND 100`：`category` 是等值，`price` 是范围。

B+ 树先按 `category` 排序，`category` 相同的再按 `price` 排序：

```
(历史, 10.00) ... (历史, 199.98)
(科幻, 10.02) ... (科幻, 50.01) (科幻, 50.03) ... (科幻, 99.97) ... (科幻, 200.00)
                  └────────── 要找的就是这一段连续区间 ──────────┘
(经济管理, ...) ...
```

MySQL 能直接定位到 `('科幻', 50)`，顺序扫描到 `('科幻', 100)` 就停。反过来建成 `(price, category)`，范围列在前，后面的 `category` 就无法再缩小扫描范围。

### 证明索引建对了

```
| Key_name           | Seq_in_index | Column_name | Cardinality | Index_type |
| idx_category_price |            1 | category    |           9 | BTREE      |
| idx_category_price |            2 | price       |       97115 | BTREE      |
```

- `Seq_in_index` 1、2：列顺序正确；
- `Cardinality`：`category` 为 9（真实 10，统计估算误差）；组合约 9.7 万，接近唯一，区分度高。

---

## 2.6 评分项 D：EXPLAIN 截图

生成方式：`run_all.sh` 用 `mysql` 客户端真实执行每条 SQL，原始输出写入 `evidence/explain-output.txt`；`render_evidence.py` 读取该真实输出渲染成 HTML（好的指标标绿、差的标红），再用 Chrome headless 截图。

| 截图 | 内容 |
|---|---|
| **`01-explain-before-after.png`** | **主截图**：同一查询建索引前后对比 |
| `02-explain-covering-order-leftmost.png` | 覆盖索引（`Using index`）、排序分页（无 filesort）、最左前缀反例 |
| `03-explain-analyze.png` | EXPLAIN ANALYZE 实际耗时：走索引 vs 全表扫描 |
| `04-denormalization.png` | 反范式对比（评分项 B 用） |
| `00-full-report.png` | 全部内容汇总长图 |

> 截图是“真实 mysql 输出的渲染图”，不是直接截的终端窗口。如老师要求原始终端截图，按第一部分第 3 节在终端执行 ②③④ 后截图即可，结果一致。

---

## 2.7 评分项 E：解释关键指标，说明索引是否生效

### 主查询建索引前后对比

```sql
EXPLAIN SELECT * FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;
```

建索引前：

```
| type | possible_keys | key  | key_len | rows  | filtered | Extra       |
| ALL  | NULL          | NULL | NULL    | 98704 |     1.11 | Using where |
```

建索引后：

```
| type  | possible_keys      | key                | key_len | rows | filtered | Extra                 |
| range | idx_category_price | idx_category_price | 135     | 2609 |   100.00 | Using index condition |
```

### 逐项解释

| 指标 | 前 → 后 | 含义 |
|---|---|---|
| **type** | `ALL` → **`range`** | `ALL` 是全表扫描，逐行读完 10 万行，最差；`range` 是索引范围扫描，只扫 B+ 树上 `('科幻',50)` 到 `('科幻',100)` 一段 |
| possible_keys | `NULL` → `idx_category_price` | 优化器认为可能用到的索引 |
| **key** | `NULL` → **`idx_category_price`** | 实际选用的索引。**非 NULL 是索引生效最直接的证据** |
| key_len | `NULL` → `135` | `category VARCHAR(32)`：32×4（utf8mb4）+ 2（长度前缀）= 130；`price DECIMAL(10,2)`：5；合计 135，**两列都用上了**（只用第 1 列会是 130） |
| rows | `98704` → **`2609`** | 预估扫描行数，下降约 38 倍；实际 `COUNT(*)` 命中也正好 2,609 |
| filtered | `1.11` → `100.00` | 读出的行中满足剩余条件的比例；100% 表示索引已精确过滤 |
| **Extra** | `Using where` → **`Using index condition`** | 见下 |

**`Using where`（建索引前）**：InnoDB 把 10 万行全部交给 Server 层，由 Server 层逐行判断 WHERE，丢掉 98.89%。

**`Using index condition`（建索引后）= 索引条件下推（ICP）**：WHERE 条件下推到存储引擎层，先用二级索引里的 `(category, price)` 判断，**满足条件的才回表**读整行。因为是 `SELECT *`，需要 title 等索引里没有的列，必须回表，所以不会是 `Using index`。

### 补充 1：覆盖索引 `Using index`

```sql
EXPLAIN SELECT id, category, price FROM books WHERE category = '科幻' AND price BETWEEN 50 AND 100;
```

```
| type  | key                | key_len | rows | Extra                    |
| range | idx_category_price | 135     | 2609 | Using where; Using index |
```

需要的列都在索引里（二级索引叶子节点自带主键 id），**完全不回表**。作业要求的两种 Extra 都出现了。

### 补充 2：排序分页无 filesort

`... ORDER BY price LIMIT 20` 的 Extra 仍只有 `Using index condition`，**没有 `Using filesort`**：`category` 固定时索引本身按 `price` 有序，读够 20 行即停。

### 补充 3：反例，违反最左前缀

`WHERE price BETWEEN 50 AND 100`（不带 category）→ `type=ALL, key=NULL, rows≈98841`。`price` 只在同一 category 内有序，跳过第 1 列后在整棵树上不连续，无法定位范围。

### 补充 4：EXPLAIN ANALYZE 实际耗时

| 方式 | 执行计划 | 实际耗时 | 实际扫描行数 |
|---|---|---|---|
| 走索引（`SELECT *`，要回表） | `Index range scan on books using idx_category_price ... with index condition` | **约 9 ms** | 2,609 |
| 覆盖索引（`SELECT id, category, price`） | `Covering index range scan on books using idx_category_price` | **约 1 ms** | 2,609 |
| 强制不走索引（`IGNORE INDEX`） | `Table scan on books` + `Filter` | **约 75 ms** | 100,000 |

> 覆盖索引那一行来自 2026-11-28 本机复测（缓存预热后第二次执行）；其余两行来自 `evidence/explain-output.txt`。

### 结论：索引生效

- `type` 从 `ALL` → `range`，全表扫描变为索引范围扫描；
- `key` 从 `NULL` → `idx_category_price`，索引被实际选用；
- `key_len = 135`，两列都参与定位；
- `Extra` 出现 `Using index condition`，覆盖查询时出现 `Using index`；
- 扫描行数 10 万 → 2,609，实际耗时约 75 ms → 9 ms，快约 8 倍。

---

## 2.8 五个评分点汇总

| 评分项 | 实现位置 | 一句话 |
|---|---|---|
| **A** 建表、主键、数据类型 | `sql/01_schema.sql` | 4 表主键统一 `BIGINT UNSIGNED AUTO_INCREMENT`；金额 `DECIMAL(10,2)`、BCrypt `CHAR(60)`、状态 `ENUM`、快照 `JSON`；业务唯一字段用 `UNIQUE KEY`；逻辑外键全部建索引 |
| **B** 反范式字段 + 业务解释 | `01_schema.sql`（`【冗余】`注释）、`02_seed.sql`、后端 `OrderServiceImpl`、`HW8_MYSQL.md` 第 2 节 | `orders.user_nickname / item_count / book_snapshot`、`order_items` 图书快照；读多写少 + 下单快照的业务正确性 + 代价小；EXPLAIN 证明省掉临时表和 filesort |
| **C** 复合索引 | `sql/03_index.sql` | `idx_category_price(category, price)`，等值列在前、范围列在后；`SHOW INDEX` 验证 |
| **D** EXPLAIN 截图 | `evidence/01~04-*.png` | 主截图为建索引前后对比，另含覆盖索引、最左前缀反例、EXPLAIN ANALYZE、反范式对比 |
| **E** 指标解释、索引是否生效 | `HW8_MYSQL.md` 第 4 节 | 逐项解释 type / key / key_len / rows / filtered / Extra，结论：索引生效 |

## 2.9 提交包

`hw8-submission.zip` 内容：

```
hw8-mysql/HW8_MYSQL.md
hw8-mysql/sql/01_schema.sql, 02_seed.sql, 03_index.sql, 04_explain.sql
hw8-mysql/scripts/run_all.sh, render_evidence.py
hw8-mysql/evidence/*.png, *.html, explain-output.txt, app-order-denormalized.txt
backend/src/main/java/com/bookstore/entity/Order.java
backend/src/main/java/com/bookstore/dto/OrderDto.java
backend/src/main/java/com/bookstore/service/impl/OrderServiceImpl.java
backend/src/main/resources/schema.sql
backend/src/test/java/com/bookstore/service/impl/OrderServiceImplTest.java
```

只有自己写的源码、脚本、文档和截图，不含整个工程和第三方 Jar。

---

# 第三部分：延伸问答

## Q1：什么是关系型数据库？hw8 之前用的是什么 MySQL？

**关系型数据库（Relational Database）**：
- 数据存在**二维表**里，行是一条记录，列是一个字段，每列有固定数据类型；
- 表和表之间通过**主键 / 外键**关联（如 `orders.user_id` → `users.id`）；
- 用 **SQL** 查询，可以 JOIN 多张表；
- 支持 **ACID 事务**（InnoDB）。

与之相对的是 NoSQL（Redis、MongoDB 等），不要求固定表结构。

**hw8 之前**：项目从一开始就用本机 **MySQL 8.4.9**（Homebrew）。
- 连接：`jdbc:mysql://localhost:3306/bookstore`，用户 `root`；
- 驱动：`com.mysql.cj.jdbc.Driver`（`mysql-connector-j`）；
- 访问：Spring Data JPA + Hibernate，`ddl-auto=update`（结构变化时自动加列）；
- 建表脚本：`backend/src/main/resources/schema.sql`，含 `users / books / orders / order_item / cart_item / audit_log`。

hw8 对业务库只改了一处：给 `orders` 加 3 个反范式列。hw8 的 4 个 SQL 文件用的是独立库 `bookstore_hw8`。

## Q2：什么是 DDL？SQL 语句分哪几类？

**DDL = Data Definition Language（数据定义语言）**，定义和修改数据库**结构**，不操作具体数据。

| 类别 | 全称 | 作用 | 常见语句 | hw8 对应 |
|---|---|---|---|---|
| **DDL** | Data Definition Language | 定义结构：库、表、列、索引 | `CREATE` / `ALTER` / `DROP` / `TRUNCATE` | `01_schema.sql`、`03_index.sql` |
| **DML** | Data Manipulation Language | 增删改数据 | `INSERT` / `UPDATE` / `DELETE` | `02_seed.sql` |
| **DQL** | Data Query Language | 查询 | `SELECT` | `04_explain.sql` |
| DCL / TCL | 控制 / 事务控制 | 权限、事务 | `GRANT`、`COMMIT`、`ROLLBACK` | 未用到 |

类比：**DDL 是盖房子、画格子，DML 是往格子里放东西。**

## Q3：主键（Primary Key）是什么？`id` 是怎么被使用的？

主键是**唯一标识表中每一行的列**：值唯一、不能为 NULL、每表只能有一个。在 InnoDB 中，主键就是**聚簇索引**：整行数据按主键顺序存放在 B+ 树叶子节点上。

`id` 的 5 种用法：

1. **唯一标识一行**：插入时不填，`AUTO_INCREMENT` 自动生成 1、2、3…。书名、价格可能重复，id 永远不重复。
2. **按主键查询最快**：`WHERE id = 12345` → `type=const`，从树根走 3~4 层直接拿到整行，数据量再大也几乎一样快。后端的 `GET /api/v1/book/{id}`（`BookController.java`）、实体上的 `@Id @GeneratedValue(strategy = IDENTITY)`（`Book.java`）都是这个用法。
3. **被其他表引用，用于关联**：`users.id ← orders.user_id`、`orders.id ← order_items.order_id`、`books.id ← order_items.book_id`。`02_seed.sql` 插订单时显式写 `id = n`，就是为了让 `order_items.order_id` 对得上。
4. **二级索引靠主键回表**：`idx_category_price` 叶子节点存的是 `(category, price, id)`，拿到 id 后再去聚簇索引读整行（见 Q7）。
5. **选型理由**：自增（追加写、少页分裂）、短（每个二级索引都存一份）、无符号（范围翻倍）、无业务含义（业务值可能会改）。

## Q4：users 表能理解成“10 个用户编号 1~10，每行有用户名、角色等”吗？

基本对，但要纠正三点：

1. **是“编号”不是“排名”**：id 只是按插入顺序发的号，没有“谁更重要”的含义。不过 InnoDB 在磁盘上确实按 id 顺序存放（聚簇索引）。
2. **id 不保证连续**：删掉 id=5 后新用户拿到 11，不会补回 5；插入失败或事务回滚，号也不收回。统计人数要用 `COUNT(*)`，不能看最大 id。
3. **username、role 叫“列 / 字段”，不叫 key**：在数据库里 key 是专门术语，指索引或约束。

| 叫法 | 含义 | users 表例子 |
|---|---|---|
| PRIMARY KEY（主键） | 唯一标识一行，不能为空，只能有一个 | `id` |
| UNIQUE KEY（唯一键） | 值不能重复，可以有多个 | `uk_users_username`、`uk_users_email` |
| KEY / INDEX（普通索引） | 只为加速查询，允许重复 | 无 |
| 普通列 | 只存数据 | `nickname`、`role`、`phone`… |

## Q5：`PRIMARY KEY (id), UNIQUE KEY uk_users_username (username), UNIQUE KEY uk_users_email (email)` 是什么？

写在 `CREATE TABLE` 末尾的**约束**，每一行同时也建了一个索引。

```
UNIQUE KEY   uk_users_username   (username)
 约束类型      索引名（自己起）     作用的列
```

命名规范 `uk_表名_列名`（uk = unique key），报错和 `SHOW INDEX` 时一眼能认出。

每一行做两件事：

**① 约束**：插入重复值时数据库直接拒绝，即使后端漏了检查或并发注册，也能兜底：

```
ERROR 1062 (23000): Duplicate entry 'tom' for key 'users.uk_users_username'
```

**② 索引**：登录时 `WHERE username = 'tom'` 直接走 `uk_users_username`，`type=const`，不全表扫描。

| | PRIMARY KEY | UNIQUE KEY |
|---|---|---|
| 值能否重复 | 不能 | 不能 |
| 能否为 NULL | **不能** | **可以**，多行 NULL 不算重复（`email DEFAULT NULL` 正是如此） |
| 每表几个 | **1 个** | 多个 |
| 索引类型 | 聚簇索引，叶子存整行 | 二级索引，叶子存 `(列值, id)` |

**为什么不用 username 当主键**：用户名可能改；字符串主键长，每个二级索引都要存一份；字符串不递增，插入会导致页分裂。

## Q6：`02_seed.sql` 具体是怎么写的？

seed 即“种子数据”，往空表里预先填测试数据。共 5 段：

| 段 | 内容 | 关键技巧 |
|---|---|---|
| 0 准备 | `USE bookstore_hw8; SET SESSION cte_max_recursion_depth = 200000;` | 默认递归上限 1000，调大 |
| 1 图书 10 万 | 递归 CTE 生成 n = 1~100000，`INSERT ... SELECT` 一条插完 | `LPAD` 补零、`ELT(1 + n % 10, ...)` 轮流取类别、`RAND(n)` 带种子可复现 |
| 2 用户 1000 | 同样方法，昵称“读者0001”~“读者1000” | 所有人共用同一个 BCrypt 哈希 |
| 3 订单 1 万 | ① 临时表 `tmp_order_seq` 决定订单归属用户 `1 + (n*37) % 1000`；② 插 `orders`（复制昵称，id = n）；③ 与 2 行小表 JOIN 生成 2 万条 `order_items`，`b.id = 1 + (n*131 + k*49999) % 100000` 选书并复制快照；④ `GROUP BY` + `JSON_ARRAYAGG` 回填主表冗余字段 | 模拟真实下单：先详情、后汇总 |
| 4 收尾 | `DROP TEMPORARY TABLE`；`ANALYZE TABLE` | 更新统计信息，EXPLAIN 的 rows 才准确 |

各列生成规则（n = 1 示例）：

| 列 | 表达式 | 示例 |
|---|---|---|
| isbn | `CONCAT('978-7-', LPAD(n, 8, '0'))` | `978-7-00000001` |
| category | `ELT(1 + n % 10, '文学小说','科幻',...)` | `科幻` |
| title | `CONCAT(类别, '·模拟图书 ', n)` | `科幻·模拟图书 1` |
| author | `CONCAT('作者', 1 + n % 5000)` | `作者2` |
| publish_date | `DATE_ADD('2000-01-01', INTERVAL n % 9000 DAY)` | `2000-01-02` |
| price | `ROUND(10 + RAND(n) * 190, 2)` | 10.00 ~ 200.00 |
| stock | `n % 500` | 0 ~ 499 |
| sales | `(n * 7919) % 100000` | 乘质数打乱 |
| rating | `ROUND(3 + (n % 21) / 10, 1)` | 3.0 ~ 5.0 |

## Q7：EXPLAIN 是什么？

**EXPLAIN 查看 SQL 的执行计划**：在 SQL 前加 `EXPLAIN`，MySQL **不真正执行**，而是告诉你它打算怎么执行：读哪些表、用不用索引、预计扫多少行、是否需要额外排序或临时表。

类比：SQL 是告诉导航“去哪”，EXPLAIN 是先看导航规划的路线（走高速 = 索引，走小路 = 全表扫描）。

| 列 | 含义 | 重要度 |
|---|---|---|
| id / select_type / table | 查询序号、类型、访问的表 | |
| **type** | 访问类型：`system > const > eq_ref > ref > range > index > ALL` | ★★★ |
| possible_keys | 可能用到的索引 | |
| **key** | 实际用到的索引，NULL = 没用 | ★★★ |
| key_len | 用到的索引长度，判断复合索引用了几列 | ★★ |
| ref | 与索引比较的是常量还是其他表的列 | |
| **rows** | 预计扫描行数 | ★★ |
| filtered | 满足剩余条件的百分比 | ★ |
| **Extra** | 额外信息 | ★★★ |

| 变体 | 作用 | 真正执行？ |
|---|---|---|
| `EXPLAIN` | 表格形式的预估计划 | 否 |
| `EXPLAIN FORMAT=TREE` / `FORMAT=JSON` | 树形 / JSON（含成本） | 否 |
| **`EXPLAIN ANALYZE`** | 树形计划 + **实际耗时和行数**（MySQL 8.0.18+） | **是** |

hw8 中的使用思路：先看基准（建索引前）→ 加索引后对比（核心）→ 从不同角度验证（覆盖索引、排序、最左前缀反例）→ 用 EXPLAIN ANALYZE 的实际耗时佐证 → 用同样方法证明反范式收益。

## Q8：`type = range` 和 `Extra` 分别是什么意思？

`type` 是一**列**，`range` 是它的一个**取值**；`Extra` 本身是一**列**。

### range：索引范围扫描

1. 从 B+ 树根往下找到起点 `('科幻', 50.00)`；
2. 沿叶子节点链表顺序往后读；
3. 读到超出 `('科幻', 100.00)` 就停。

```
... (历史,199.98) | (科幻,10.02) ... (科幻,49.99) | (科幻,50.01) ... (科幻,99.97) | (科幻,100.03) ...
                                                  ↑ 起点                 终点 ↑
                                                  └── 只扫这一段，2609 条 ──┘
```

产生 range 的条件：`BETWEEN`、`> < >= <=`、`IN (...)`、前缀 `LIKE 'abc%'`、`IS NULL`、`OR` 组合。

| type | 含义 | 例子 |
|---|---|---|
| `system` / `const` | 主键或唯一键等值，最多 1 行 | `WHERE id = 5` |
| `eq_ref` | JOIN 时被驱动表按主键 / 唯一键匹配 | `JOIN users u ON u.id = o.user_id` |
| `ref` | 普通索引等值，可能多行 | `WHERE user_id = 42`（反范式订单查询） |
| **`range`** | **索引范围扫描** | **hw8 主查询** |
| `index` | 扫描整棵索引树 | 只查索引列且无可用过滤条件 |
| `ALL` | 全表扫描 | 建索引前的 hw8 主查询 |

范围查询能达到 `range` 就是最好结果。

### Extra 常见取值

| 类别 | 值 | 含义 | hw8 中出现在哪 |
|---|---|---|---|
| 好 | **`Using index`** | 覆盖索引，完全不回表 | `SELECT id, category, price`、`COUNT(*)` |
| 好 | **`Using index condition`** | 索引条件下推，先在索引上过滤再回表 | 主查询 `SELECT *` |
| 好 | `Backward index scan` | 倒序扫描索引，`ORDER BY ... DESC` 免排序 | 反范式订单查询 |
| 中性 | `Using where` | Server 层再过滤；配合 `ALL` 时效率低 | 建索引前 |
| 中性 | `Using where; Using index` | 覆盖索引 + Server 层判断，仍不回表 | 覆盖索引查询 |
| 差 | **`Using filesort`** | 需要额外排序 | 范式化订单查询 |
| 差 | **`Using temporary`** | 需要临时表 | 范式化订单查询 |

主查询完整流程：

```
① type=range：在 idx_category_price 上从 ('科幻',50) 扫到 ('科幻',100)，得到 2609 条 (category, price, id)
② Using index condition：在存储引擎层用 category、price 检查 WHERE
③ 回表：拿 id 去聚簇索引读整行（SELECT * 需要 title、author 等）
④ 返回 2609 行
```

一句话：**range 回答“怎么找”（只扫索引的一段），Extra 回答“还做了什么”（`Using index condition` 先过滤再回表，`Using index` 连回表都省了）。**

## Q9：什么是“回表”？什么时候不需要回表？

| | 主键索引（聚簇索引） | 二级索引（`idx_category_price`） |
|---|---|---|
| 排序依据 | `id` | `(category, price)` |
| 叶子节点存 | **整行数据** | **索引列 + 主键**：`(category, price, id)` |

**回表**：先在二级索引上找到符合条件的 id，再**拿每个 id 回到主键索引查一次**，读出整行。

```
① 二级索引范围扫描：(科幻,50.01,id=37) (科幻,50.03,id=812) (科幻,50.07,id=5541) ...  共 2609 条
                          │ 回表                │ 回表                │ 回表
② 主键索引：         id=37 → 整行          id=812 → 整行        id=5541 → 整行
```

代价：2,609 条结果回表 2,609 次，且 id 在主键索引里分散，是随机读。`Using index condition` 只能**减少**回表次数，不能消除。

**不需要回表的情况**：

1. **覆盖索引**：SELECT / WHERE / ORDER BY 用到的列都在二级索引里。

| 查询 | 是否回表 | Extra |
|---|---|---|
| `SELECT *` | 回表 | `Using index condition` |
| `SELECT id, title` | 回表（title 不在索引里） | `Using index condition` |
| `SELECT id, category, price` | **不回表** | **`Using where; Using index`** |
| `SELECT COUNT(*)` | **不回表** | **`Using where; Using index`** |

   判断方法：**Extra 出现 `Using index`（不是 `Using index condition`）就是没有回表。**

2. **直接按主键查**：`WHERE id = 12345` → `type=const, key=PRIMARY`，叶子节点就是整行，没有“回”这一步。
3. **全表扫描**：`type=ALL` 直接扫聚簇索引，也不回表，但扫了所有行，更慢。

**本机实测（2026-11-28，缓存预热后）**：同样扫 2,609 条索引记录，`SELECT *`（回表）约 **8.8 ms**；`SELECT id, category, price`（EXPLAIN ANALYZE 显示 `Covering index range scan`）约 **1.0 ms**，**省掉回表后快约 8 倍**。

**实际应用：延迟关联**。列表页只查索引里的列（不回表），点进详情页再 `WHERE id = ?` 查整行（`const`，一次即可）。

## Q10：怎么从 EXPLAIN 一眼判断“索引生效”？

```
type    = range                  ← 不是 ALL，没有全表扫描
key     = idx_category_price     ← 不是 NULL，实际用了这个索引
key_len = 135                    ← 等于两列长度之和，复合索引两列都用上
rows    = 2609                   ← 从约 10 万降到 2609
Extra   = Using index condition  ← 先用索引过滤再回表（覆盖查询时为 Using index）
```

五项都满足，即可得出结论：**复合索引 `idx_category_price` 生效**。
