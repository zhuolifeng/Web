# 作业 9 讲解　MongoDB 嵌套书评与聚合管道

> 实验目录为 [hw9-mongodb](../hw9-mongodb/)。答辩时先展示一条完整书评，再展示同一本书的六行数据，最后跑管道。重点是解释**为什么 9 条回复只能算出 6 个评分**。
>
> 第一部分给出运行和复现命令，第二部分逐项对照 5 分评分标准，第三部分是原理与延伸问答，第四部分逐行讲解两个脚本。

《三体（全集）》在现有书城的 `books.id` 为 4。本次实验为它单独准备了 6 条书评，平均分为 **4.0**，回复总数为 **9**。评分点看 mongosh 的输出即可。书城详情页的“读者评价”区使用同一个集合，可作为补充演示，见 2.6 第五步。页面顶部的评分仍来自 MySQL。

---

# 第一部分　全流程运行命令

## 0. 前置检查

本机通过 Docker Desktop 运行 MongoDB 8.0.40。容器里已有 mongosh。Python 3 和 Chrome 供自动截图使用。

```bash
cd /Users/zhuolifeng/work_dir/Web/hw9-mongodb
docker version
docker compose version
docker compose ps
lsof -nP -iTCP:27017 -sTCP:LISTEN
```

若 Docker 服务未启动，打开 Docker Desktop，或执行 `docker desktop start`。端口没有输出表示空闲。如果是本实验的容器占用，后面的启动命令可以直接重跑。

`docker-compose.yml` 将端口绑定到 `127.0.0.1:27017`，实验实例只供本机使用。数据在命名卷 `review-data`，脚本目录只读挂载到容器内的 `/hw9`。5 个评分点不依赖 MySQL、Redis 或 Spring Boot，只有 2.6 第五步的网页演示需要。

**数据在哪里？** 评价存在 MongoDB 的 `bookstore_hw9` 库、`reviews` 集合中，项目目录下没有对应的数据文件。库名写在 `01_seed.js` 第 2 行，首次写入时自动创建。物理文件在容器的 `/data/db`，对应 Docker 命名卷 `hw9-mongodb_review-data`，内容是二进制，需用 mongosh 查看。

**两个 JS 文件是什么？** 它们是 JavaScript，由 MongoDB 的命令行工具 mongosh 执行，作用相当于 MySQL 的 `.sql` 脚本。`01_seed.js` 写入数据，`02_aggregate.js` 查询并核对结果。

## 1A. 一键复现

> 演示时请用 1B 或 2.6 的命令。本脚本会重新生成 `evidence/` 中的截图，把首次插入的 `upserted=7` 覆盖成 `upserted=0 matched=7`。

```bash
./scripts/run_all.sh
```

该脚本依次等待 MongoDB 就绪、写入样本、执行聚合与断言、保存终端输出并截图。末尾应看到下列数据。

```text
bookId: 4
averageRating: 4
reviewCount: 6
totalReplies: 9
PASS   bookId=4  /  bookId=3  /  无评论
```

| 产物 | 打开时看什么 |
| --- | --- |
| [01_seed.txt](../hw9-mongodb/evidence/01_seed.txt) | MongoDB 版本、写入计数、一条完整评论和七行明细 |
| [01_seed.png](../hw9-mongodb/evidence/01_seed.png) | 首次插入结果，`replies` 内有三条子文档 |
| [02_aggregate.txt](../hw9-mongodb/evidence/02_aggregate.txt) | 实际提交给数据库的管道、返回值与断言 |
| [02_aggregate.png](../hw9-mongodb/evidence/02_aggregate.png) | 提交时展示查询和结果的截图 |

同作业 8 的截图流程，[render_evidence.py](../hw9-mongodb/scripts/render_evidence.py) 读取同名 TXT 并交给无头 Chrome 显示和截图。所有评分和计数均由 MongoDB 计算。重新运行会更新证据文件。

## 1B. 分步演示

以下命令都在 `hw9-mongodb/` 下运行。先启动数据库并检测连接。

```bash
docker compose up -d --wait
docker compose exec -T mongo mongosh --quiet --eval 'db.adminCommand({ping:1})'
docker compose exec -T mongo mongosh --quiet --file /hw9/01_seed.js
```

首次运行会看到 `upserted=7 matched=0`，再次运行会看到 `upserted=0 matched=7`。两种结果都正常。接下来进入交互终端。

```bash
docker compose exec mongo mongosh --quiet
```

以下是 **mongosh 命令**，可逐条粘贴。

```javascript
use bookstore_hw9
db.reviews.findOne({ _id: "hw9-01" })
db.reviews.countDocuments({})
db.reviews.countDocuments({ bookId: 4 })
db.reviews.countDocuments({ bookId: 4, "replies.0": { $exists: true } })
db.reviews.getIndexes()
```

三个计数依次是 **7、6、5**。`replies.0` 指向数组的第一个元素，存在即表示至少有一条回复。还可以现场列出每条评价的分数和回复数。

```javascript
db.reviews.aggregate([
  { $match: { bookId: 4 } },
  { $project: { reviewer: 1, rating: 1, replyCount: { $size: "$replies" } } },
  { $sort: { _id: 1 } }
])
```

| 评论主键 | 评论人 | 评分 | 回复数 |
| --- | --- | ---: | ---: |
| hw9-01 | 小林 | 5 | 3 |
| hw9-02 | 阿青 | 4 | 1 |
| hw9-03 | 小舟 | 5 | 2 |
| hw9-04 | 南星 | 3 | 1 |
| hw9-05 | 清和 | 5 | 2 |
| hw9-06 | 晓雨 | 2 | 0 |

在 mongosh 输入 `exit` 返回终端，执行全套查询。

```bash
docker compose exec -T mongo mongosh --quiet --file /hw9/02_aggregate.js
```

## 2. 现场展示一个容易算错的反例

重新进入 mongosh，执行下面的**错误写法**，让同学先猜平均分。

```javascript
use bookstore_hw9
db.reviews.aggregate([
  { $match: { bookId: 4 } },
  { $unwind: "$replies" },
  { $group: { _id: "$bookId", wrong: { $avg: "$rating" }, n: { $sum: 1 } } }
])
```

实测 `wrong = 4.666666666666667`，`n = 9`。去掉最后的 `$group` 再执行一次，可以看到 `$unwind` 之后的 9 行。`$unwind` 为每条回复复制一份所属评论，评分也跟着复制。

| 行 | 评论 | 这一行的回复人 | 被复制的 `rating` |
| ---: | --- | --- | ---: |
| 1 | hw9-01 小林 | 阿青 | 5 |
| 2 | hw9-01 小林 | 小舟 | 5 |
| 3 | hw9-01 小林 | 南星 | 5 |
| 4 | hw9-02 阿青 | 小林 | 4 |
| 5 | hw9-03 小舟 | 南星 | 5 |
| 6 | hw9-03 小舟 | 阿青 | 5 |
| 7 | hw9-04 南星 | 清和 | 3 |
| 8 | hw9-05 清和 | 小林 | 5 |
| 9 | hw9-05 清和 | 小舟 | 5 |

`$avg` 只看到 9 行，不知道其中几行来自同一条评论，于是出现两个错误。

1. **重复计分**。小林只打了一次 5 分，因为有 3 条回复，被算了 3 次。
2. **评分消失**。hw9-06 晓雨打了 2 分，但 `replies` 是空数组，展开后产生 0 行，这个 2 分没有参与计算。

| 算法 | 计算过程 | 结果 |
| --- | --- | ---: |
| 错误，按回复数加权 | (5×3 + 4×1 + 5×2 + 3×1 + 5×2 + 2×0) ÷ 9 = 42 ÷ 9 | 4.67 |
| 正确，每条评论算一次 | (5 + 4 + 5 + 3 + 5 + 2) ÷ 6 = 24 ÷ 6 | 4 |

错误的本质是**统计单位变了**。平均分应以评论为单位，回复总数应以回复为单位，而 `$unwind` 把每一行从“一条评论”变成了“一条回复”。这时展示 2.4 中的正确管道。

## 3. 提交和收尾

在仓库根目录执行打包命令。参数 9 表示只更新作业 9 的 ZIP。脚本按文件清单收录，不会打包整个项目。

```bash
cd /Users/zhuolifeng/work_dir/Web
python3 scripts/package_hw9_hw10.py 9
unzip -t hw9-submission.zip
unzip -Z1 hw9-submission.zip
docker compose -f hw9-mongodb/docker-compose.yml stop
```

提交 `hw9-submission.zip`。共 27 个文件，包含实验报告、部署配置、MongoDB 脚本、运行证据，以及接入书城的前后端源码和测试。教学笔记留在 `docs/`。停止容器会保留实验数据，下次执行 `up -d --wait` 可继续。

## 4. 常见问题

| 现象 | 排查方法 |
| --- | --- |
| 宿主机提示找不到 mongosh | 用 `docker compose exec mongo mongosh` 进入容器 |
| `27017` 被占用 | 看 `docker compose ps`。如另有 MongoDB 在运行，可把映射左边改为 `127.0.0.1:27019`，容器内部仍用 27017 |
| 查询返回空 | 在 mongosh 检查 `db.getName()`，确认库名及 `bookId` 是数值 4 |
| 没有 Chrome | 使用 1B 直接演示。装好 Chrome 后执行 `python3 scripts/render_evidence.py` 即可重新截图 |
| 评论数不等于 6 | 网页上新增过 4 号书的评价，属正常现象，断言会按当前数据核对。要恢复样本，在 mongosh 执行 `db.reviews.deleteMany({ _id: /^web-/ })`，再重跑写入脚本 |

---

# 第二部分　作业要求与 5 个评分点

题目背景提到了购物车。具体交付项集中在图书评价、嵌套回复和按书统计，因此沿用书城的图书编号，在独立库中完成实验，再由书城后端读写同一个集合。

## 2.1 文档结构　1 分

[01_seed.js](../hw9-mongodb/scripts/01_seed.js) 中第一条评价可简化为如下结构。

```javascript
{
  _id: "hw9-01", bookId: 4, reviewer: "小林", rating: 5,
  text: "古筝行动那一段读得手心出汗。",
  replies: [
    { reviewer: "阿青", text: "我也反复读了好几次。" },
    { reviewer: "小舟", text: "那段的节奏特别紧。" },
    { reviewer: "南星", text: "读完才明白纳米材料的伏笔。" }
  ]
}
```

一条评论对应一个文档。`_id` 唯一区分评论，同一 `bookId` 允许出现多次。`rating` 使用数值类型，便于计算均分。回复和正文常一起显示，放进同一个文档即可一次读取。空回复统一存 `[]`，便于统计。

> **答辩这样说**　“一条评价是一个文档，有评论人、打分和文本，还有一个 `replies` 数组，数组里每个元素是一个子文档。评价和回复通常一起显示，内嵌后一次查询就能读出来，不需要 JOIN。”
>
> 展示 `01_seed.js` 第 4 至 8 行和 `01_seed.png`。

## 2.2 插入样本　1 分

核心写入逻辑如下。

```javascript
reviews.bulkWrite(samples.map(doc => ({
  replaceOne: { filter: { _id: doc._id }, replacement: doc, upsert: true }
})))
```

真正写入数据库的是 `bulkWrite` 这一句。在它之前，`samples` 只是内存中的数组。执行分两步。

1. `samples.map(...)` 仍在内存中，把 7 条评价转成 7 个写操作。
2. `bulkWrite(...)` 把 7 个操作一次发给 MongoDB。

以第一条为例，转换后的写操作如下。

```javascript
{
  replaceOne: {
    filter: { _id: "hw9-01" },        // 找哪一条
    replacement: {                    // 用什么替换，即整个 doc
      _id: "hw9-01", bookId: 4, reviewer: "小林", rating: 5, text: "...",
      replies: [ {阿青...}, {小舟...}, {南星...} ]
    },
    upsert: true                      // 找不到就插入
  }
}
```

| 情况 | MongoDB 的处理 | 计数 |
| --- | --- | --- |
| 首次运行，没有该 `_id` | 插入整个文档 | `upserted` 加 1 |
| 重跑，已有该 `_id` | 用新文档替换整个旧文档 | `matched` 加 1 |

**回复是怎么写进去的？** 没有单独处理。`replies` 是评价文档的一个字段，跟着整条评价一起写入，所以 7 条评价连同 10 条回复只需 7 个操作。单个文档的写入是原子的，不会出现评价写入了、回复只写了一半的情况。MySQL 通常需要评论表和回复表两张表，并用事务保证一致。

**重跑时回复会怎样？** `replaceOne` 替换整个文档，不会逐条合并回复。若在网页上给 hw9-01 追加了第 4 条回复，重跑后会恢复成样本里的 3 条。网页新发表的评价主键以 `web-` 开头，不受影响。

前五条都含非空回复，加上第七条共 6 条，超过要求的 5 条。第六条故意保留低分和空数组，第七条是书号 3 的《活着》，有 5 分和 1 条回复。两个对照分别验证空数组和书号过滤。

> **答辩这样说**　“我用 `bulkWrite` 写入 7 条，其中 6 条带回复。每条有固定的 `_id` 并开启 `upsert`，首次运行是插入，重跑是整体替换，所以数据不会重复。”
>
> 展示 `01_seed.js` 第 30 至 32 行和截图中的 `upserted=7`。现场重跑显示 `matched=7` 属正常现象。

## 2.3 按书过滤　1 分

```javascript
{ $match: { bookId: 4 } }
```

输入 7 条，输出 6 条。写入时已对 `bookId` 建立普通索引。放在管道开头可以让数据库先筛掉其他书，两个分支都会得到相同的目标数据。漏掉这一步会把别的书的回复计入总数。

> **答辩这样说**　“`$match` 放在第一步，把 7 条筛成 4 号书的 6 条，后面处理的数据更少，也能用上 `bookId` 索引。3 号书那条是对照，证明别的书没有混进来。”
>
> 展示 `02_aggregate.js` 第 5 行。

## 2.4 平均分与 2.5 回复总数　各 1 分

以下可直接在选好库的 mongosh 里运行。脚本 [02_aggregate.js](../hw9-mongodb/scripts/02_aggregate.js) 把书号提取成参数，以便复用。

```javascript
db.reviews.aggregate([
  { $match: { bookId: 4 } },
  { $facet: {
    scores: [
      { $group: {
        _id: "$bookId",
        averageRating: { $avg: "$rating" },
        reviewCount: { $sum: 1 }
      } }
    ],
    replies: [
      { $unwind: "$replies" },
      { $count: "total" }
    ]
  } },
  { $unwind: "$scores" },
  { $project: {
    _id: 0,
    bookId: "$scores._id",
    averageRating: "$scores.averageRating",
    reviewCount: "$scores.reviewCount",
    totalReplies: { $ifNull: [{ $arrayElemAt: ["$replies.total", 0] }, 0] }
  } }
])
```

**读懂每一步的输出**是讲解重点。

| 阶段 | 输入 | 输出 |
| --- | --- | --- |
| `$match` | 整个集合 | 4 号书的 6 条评论 |
| `scores` 分支 | 6 条评论 | `[{_id:4, averageRating:4, reviewCount:6}]` |
| `replies` 分支 | 同样的 6 条评论 | 展开出 9 条回复，计数后为 `[{total:9}]` |
| `$facet` 汇合 | 两个分支结果 | 一个含 `scores`、`replies` 两个数组的文档 |
| `$unwind: "$scores"` | 一项分组 | 把分组对象取出供投影读取，没有评分分组时没有输出 |
| `$project` | 汇合后的对象 | `{bookId:4, averageRating:4, reviewCount:6, totalReplies:9}` |

第二次 `$unwind` 操作的是评分分组数组。若有评价但所有回复数组都为空，回复分支会产生空数组，`$arrayElemAt` 取不到第一项，`$ifNull` 用 0 补齐。

**读管道时分清两种 `$`**。键名上的 `$` 是操作符，如 `$match`、`$avg`。字符串值里的 `$` 表示取字段，如 `"$rating"` 是取文档的 `rating` 值。

### 为什么用 `$facet` 分两路

`$facet` 把同一批输入同时交给多条子管道，各算各的，再把结果放进一个文档。`scores` 和 `replies` 是自己起的分支名。

```text
                4 号书的 6 条评论
                       │ $facet
          ┌────────────┴────────────┐
     scores 分支                replies 分支
     没有展开，仍是 6 行         $unwind 展开成 9 行
     $avg → 24 ÷ 6 = 4         $count → 9
          └────────────┬────────────┘
{ scores: [{_id:4, averageRating:4, reviewCount:6}], replies: [{total:9}] }
```

`$unwind` 只影响 `replies` 分支，`scores` 分支看到的仍是原来的 6 条评论。两种统计各用正确的单位，第一部分第 2 节的两个错误都不会发生。

`$facet` 不是唯一办法，Q6 用 `$size` 也能得到相同结果。这里选它，是因为题目要求演示 `$unwind`，而 `$facet` 能让展开与求平均互不干扰。

> **平均分这样说**　“按 `bookId` 分组，用 `$avg` 求平均，(5+4+5+3+5+2) ÷ 6 = 4。`$sum: 1` 表示每条评价计 1，得到 6 条。”展示第 9 行。
>
> **回复总数这样说**　“`$unwind` 把数组里的每条回复拆成一行，`$count` 再数行数，3+1+2+1+2+0 = 9。”展示第 12 至 13 行。
>
> **追问 `$facet` 这样说**　“如果先展开再求平均，有 3 条回复的评价会被算 3 次，没有回复的那条 2 分会消失，结果变成 42÷9≈4.67。分两路后，评分按评价算，回复按数组元素算，互不影响。”

## 2.6 演示步骤

第一步到第四步覆盖全部 5 分，第五步的网页演示可选。

### 演示前准备（提前做好）

确认 Docker Desktop 已打开，然后启动 MongoDB。

```bash
cd /Users/zhuolifeng/work_dir/Web/hw9-mongodb
docker compose up -d --wait
```

在编辑器里打开 `scripts/01_seed.js` 和 `scripts/02_aggregate.js`。

### 第一步：写入数据（评分点 1、2）

```bash
docker compose exec -T mongo mongosh --quiet --file /hw9/01_seed.js
```

- 指输出里的 `hw9-01`：“一条评价是一个文档，有评论人、打分、文本，还有嵌套的 `replies` 数组。”
- 指下面的 7 行列表：“共 7 条，其中 6 条带回复，超过要求的 5 条。”
- 看到 `upserted=0 matched=7`：“数据之前已写入，重跑是按 `_id` 替换，不会重复。首次插入的 `upserted=7` 在截图 `evidence/01_seed.png` 里。”

### 第二步：执行聚合（评分点 3、4、5）

```bash
docker compose exec -T mongo mongosh --quiet --file /hw9/02_aggregate.js
```

对着 `02_aggregate.js` 指三处。

| 行 | 怎么说 |
| --- | --- |
| 5 | “`$match` 只留 4 号书，7 条变 6 条。” |
| 9 | “`$group` 加 `$avg` 求平均，24÷6 = 4。” |
| 12～13 | “`$unwind` 把每条回复拆成一行，`$count` 数出 9。” |

最后指结果：`averageRating: 4, reviewCount: 6, totalReplies: 9`，以及 `PASS`。

### 第三步：演示错误写法（说明为什么用 `$facet`）

```bash
docker compose exec mongo mongosh --quiet bookstore_hw9
```

进入 mongosh 后粘贴以下语句。

```javascript
db.reviews.aggregate([
  { $match: { bookId: 4 } },
  { $unwind: "$replies" },
  { $group: { _id: "$bookId", wrong: { $avg: "$rating" }, n: { $sum: 1 } } }
])
```

> “先展开再求平均会得到 4.67。有 3 条回复的评价被算了 3 次，没有回复的那条 2 分消失了。所以我用 `$facet` 分两路，各算各的。”

输入 `exit` 退出。

### 第四步：展示截图

打开 `evidence/02_aggregate.png`，里面同时有管道语句和运行结果，对应题目要求的截图。

### 第五步：网页演示（可选）

使用演示库 `bookstore_hw10`，不需要 Kafka。先确认 8080 和 3000 端口空闲。

**终端 1，后端**（启动约需 1 分钟，建议提前开好）

```bash
cd /Users/zhuolifeng/work_dir/Web
docker compose -f backend/redis/docker-compose.yml up -d
java -jar backend/target/bookstore-backend-0.0.1-SNAPSHOT.jar \
  '--spring.datasource.url=jdbc:mysql://localhost:3306/bookstore_hw10?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai' \
  --spring.kafka.listener.auto-startup=false
```

日志里会有一条 Kafka 连接错误 `Could not configure topics` 和一段异常栈，不影响评价功能。出现 `Started BookstoreApplication` 即启动成功。若 jar 不存在或改过后端代码，先执行 `mvn -f backend/pom.xml -DskipTests package`。

**终端 2，前端**（首次运行前先执行 `npm ci`）

```bash
cd /Users/zhuolifeng/work_dir/Web/frontend && npm start
```

1. 打开 `http://localhost:3000/book/4`，滚到底部：“4.0 分、6 条评价、9 条回复，和刚才的聚合结果一致。”
2. 用 `hw9demo` / `demo2026` 登录，打开 `http://localhost:3000/book/6`，发一条评价再回复，统计会立即更新。**不要在 4 号书上发**，否则 4.0 / 6 / 9 会变。

### 演示后收尾

在两个终端按 `Ctrl+C`，然后执行以下命令。第二条会删除所有网页上发表的评价，恢复成 7 条样本。

```bash
cd /Users/zhuolifeng/work_dir/Web/hw9-mongodb
docker compose exec -T mongo mongosh --quiet bookstore_hw9 --eval 'db.reviews.deleteMany({_id: /^web-/})'
docker compose stop
docker compose -f ../backend/redis/docker-compose.yml stop
```

### 一句话总结

> “先按书号筛选，评分按评价算，回复按数组元素算，两路用 `$facet` 分开，最后合成一行。”

## 2.7 接入书城的代码（评分标准之外）

| 层 | 文件 | 讲什么 |
| --- | --- | --- |
| 依赖与连接 | `pom.xml`、`reviews.properties`、`review/ReviewConfig.java` | 引入 Spring Data MongoDB，配置并加载连接地址 |
| 文档映射 | `review/Review.java` | `@Document` 对应集合，`List<Reply>` 对应内嵌数组 |
| 查询 | `review/ReviewRepository.java` | `@Aggregation` 里就是 2.4 的管道，`$push` 追加回复 |
| 业务 | `review/ReviewService.java` | 核对图书是否存在，重复评价返回 409，MongoDB 故障返回 503 |
| 接口 | `review/ReviewController.java` | 读取公开，写入需登录，评论人取自 JWT |
| 前端请求 | `services/bookService.js` | 新增 `reviews`、`addReview`、`addReply` 三个方法 |
| 评价区 | `components/BookReviews.js`、`BookReviews.css` | 展示统计、嵌套回复和表单，提交后重新读取 |
| 详情页 | `pages/BookDetailPage.js` | 在页面底部引入 `<BookReviews>` |

后端文件在 `backend/src/main/` 下，前端文件在 `frontend/src/` 下。

```text
打开 /book/4 → BookReviews.js → bookService.reviews(4)
  → ReviewController → ReviewService → ReviewRepository
  → MongoDB 执行聚合管道 → 返回均分、评价数、回复数和评价列表 → 页面显示
```

**为什么回复用 `$push`？** 如果先读出整个文档、改完再写回，两人同时回复时后写的会覆盖先写的。`$push` 由数据库在单个文档内原子执行，两条都会保留。

**怎样保证一人一评？** `_id` 是 `web-书号-用户名`。主键唯一，第二次插入会被数据库拒绝，不需要先查再写。

---

# 第三部分　延伸问答

## Q1　MongoDB 和前面作业的 MySQL 怎么对应？

可以把数据库、集合、文档粗略对应到数据库、表、行。文档中的字段可以直接是数组或子文档。在关系模型中也能用评论表和回复表表达一对多，再通过评论 ID 连接。

## Q2　JSON 和 BSON 有什么关系？

脚本里使用 JavaScript 对象表示文档，便于阅读和编写。MongoDB 存储时使用 BSON，它能表达日期、ObjectId、整数等多种类型。`bookId: 4` 与 `bookId: "4"` 类型不同。

## Q3　`$group` 中为什么又有一个 `_id`？

原文档的 `_id` 对应一条评价。分组阶段的 `_id` 指定按什么归类，写成 `"$bookId"` 就把同书评论归入同一组。最后用投影把这个分组键改名为 `bookId`。

## Q4　为什么 `$sum: 1` 能数评论？

进入分组的每条记录都贡献 1。分组前保留一条记录对应一条评论，求和结果就是评论数。展开后每条记录对应一条回复，同样的求和就变成了回复数。

## Q5　给 `$unwind` 加 `preserveNullAndEmptyArrays` 能解决加权问题吗？

只能让空数组对应的文档留下来。含三条回复的那条 5 分评论仍会出现三次。若直接对保留行数求和，还会把那条空数组算成一次回复。实测得到 44 ÷ 10 = 4.4，仍然不是 4。

## Q6　能只用数组长度求和吗？

可以。下面的等价写法便于交叉验证，本题提交管道保留了要求演示的显式展开步骤。

```javascript
db.reviews.aggregate([
  { $match: { bookId: 4 } },
  { $group: {
    _id: "$bookId",
    averageRating: { $avg: "$rating" },
    totalReplies: { $sum: { $size: "$replies" } }
  } }
])
```

## Q7　如果要一次统计所有图书，能直接去掉 `$match` 吗？

当前回复分支的 `$count` 只产生一个总数。去掉过滤后，每本书会读到同一个跨书总数。可用 Q6 的写法去掉过滤，以 `bookId` 分组并分别对数组长度求和。

## Q8　如果一条书评积累了很多回复怎么办？

当回复量持续增长、需要单独分页或频繁更新时，可以把回复拆到独立集合，用 `reviewId` 关联，并按评论和时间查询。当前样本只有少量短回复，内嵌结构适合一次读取。

## Q9　答辩时如何用一句话概括？

先按书号筛选。评分对每条评论只算一次，回复对每个数组元素算一次。两种统计通过 `$facet` 分开完成，最后合成一行。

---

# 第四部分　两个脚本逐行讲解

## 4.1 `01_seed.js`　写入数据

| 行 | 作用 |
| --- | --- |
| 1 | 注释，说明书号与书城一致，固定 `_id` 使重跑不会产生重复数据 |
| 2 | `db` 是 mongosh 自带的数据库对象，`getSiblingDB` 切到 `bookstore_hw9`，`.reviews` 取集合 |
| 3 | 开始定义数组 `samples`，此时数据只在内存中 |
| 4～8 | 第一条评价，含主键、书号、评论人、打分、文本，以及 `replies` 中的 3 个子文档 |
| 9～22 | 第 2 至 5 条评价，回复数依次为 1、2、1、2 |
| 23～24 | 第 6 条，2 分且 `replies: []`，验证没有回复的评价仍计入均分 |
| 25～27 | 第 7 条，属于 3 号书《活着》，验证 `$match` |
| 28 | 数组结束 |
| 29 | 为 `bookId` 建升序索引，已存在时不会重复建。只建索引，不写评价 |
| **30～32** | **把数据写入数据库**，详见 2.2。返回的计数存入 `write` |
| 33 | 打印 MongoDB 版本和集合全名 |
| 34 | 打印新插入数和匹配数，首次为 7 和 0，重跑为 0 和 7 |
| 35 | 查出 `hw9-01` 并打印，展示嵌套结构 |
| 36 | 打印表头 |
| 37～39 | 查出全部评价，按 `_id` 升序逐条打印，`r.replies.length` 是回复数 |

## 4.2 `02_aggregate.js`　聚合查询

**第 1 至 23 行定义管道，此时还没有执行。**

| 行 | 作用 | 这一步之后的数据 |
| --- | --- | --- |
| 1 | 取到同一个集合 | |
| 3～4 | 定义函数 `pipeline(bookId)`，返回管道数组，换书号即可复用 | |
| **5** | `$match` 按书号筛选，`{ bookId }` 是 `{ bookId: bookId }` 的简写 | 7 条变 6 条 |
| 6～7 | 注释，以及用 `$facet` 把 6 条评论同时交给两个分支 | |
| **8～10** | `scores` 分支，`$group` 按书号分组，`$avg` 求均分，`$sum: 1` 计数 | `[{_id:4, averageRating:4, reviewCount:6}]` |
| **11～14** | `replies` 分支，`$unwind` 把一条回复变成一行，`$count` 数行数 | 9 行，再变成 `[{total:9}]` |
| 15 | 两个分支的结果合进一个文档 | `{scores:[...], replies:[...]}` |
| 16 | 把 `scores` 中唯一的一项从数组里取出，只整理格式，与统计回复无关 | `scores` 变成对象 |
| 17～21 | `$project` 选择输出字段，`$arrayElemAt` 取第一项，取不到时 `$ifNull` 补 0 | `{bookId:4, averageRating:4, reviewCount:6, totalReplies:9}` |
| 22～23 | 管道数组和函数结束 | |

**第 25 至 32 行执行并打印。**

| 行 | 作用 |
| --- | --- |
| 25 | 用书号 4 生成管道 |
| 26 | 打印版本、集合名和书名 |
| 27～29 | 打印管道本身，让截图同时包含查询语句和结果。`util.inspect` 是 Node.js 的格式化工具 |
| **30** | **真正执行聚合**，`toArray()` 把结果转成数组 |
| 31～32 | 打印标题和结果 |

**第 33 至 43 行核对结果。**

| 行 | 作用 |
| --- | --- |
| 33 | 注释，网页会新增评价，因此期望值不写死 |
| 34 | 对 4 号书和 3 号书各检查一次 |
| 35 | 用普通 `find` 取出这本书的全部原始评价 |
| 36 | 执行聚合，`[row]` 取出结果的第一项 |
| 37～38 | 检查书号，以及评价数等于原始文档数 |
| 39 | 用 `reduce` 累加评分再除以条数，与聚合均分比较。小数有误差，因此只要求相差小于 `1e-9` |
| 40 | 累加每条评价的回复数，与 `totalReplies` 比较 |
| 41 | 循环结束 |
| 42 | 用不存在的书号 -1 查询，应返回空数组 |
| 43 | 任何一个断言不成立都会报错中断，因此能打印 `PASS` 就说明全部通过 |
