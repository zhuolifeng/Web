# 作业 9 讲解　MongoDB 嵌套书评与聚合管道

> 实验目录为 [hw9-mongodb](../hw9-mongodb/)。答辩时先展示一条完整书评，再展示同一本书的六行数据，最后跑管道。重点是解释**为什么 9 条回复只能算出 6 个评分**。
>
> 第一部分给出运行和复现命令，第二部分逐项对照 5 分评分标准，第三部分是原理与延伸问答。

《三体（全集）》在现有书城的 `books.id` 为 4。本次实验为它单独准备了 6 条书评，平均分为 **4.0**，回复总数为 **9**。书城详情页原先的评分来自 MySQL，演示本题请看 mongosh 的输出。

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

`docker-compose.yml` 将端口绑定到 `127.0.0.1:27017`，实验实例只供本机使用。数据在命名卷 `review-data`，脚本目录只读挂载到容器内的 `/hw9`。本作业不依赖 MySQL、Redis、Kafka 或 Spring Boot。

## 1A. 一键复现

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

实测 `wrong = 4.666666666666667`，`n = 9`。第一条 5 分评论有 3 条回复，展开后产生 3 行。最后那条 2 分评论没有回复，展开后产生 0 行。

- 按回复数加权得到 `(5×3 + 4×1 + 5×2 + 3×1 + 5×2) ÷ 9 = 42 ÷ 9`。
- 按评论计分得到 `(5 + 4 + 5 + 3 + 5 + 2) ÷ 6 = 24 ÷ 6 = 4`。

这时展示第二部分中的正确管道。用同一组数据就能说明 `$facet` 的作用。

## 3. 提交和收尾

在仓库根目录执行打包命令。脚本按文件清单同时更新本次两份 ZIP，不会收录整个项目。

```bash
cd /Users/zhuolifeng/work_dir/Web
python3 scripts/package_hw9_hw10.py
unzip -t hw9-submission.zip
unzip -Z1 hw9-submission.zip
docker compose -f hw9-mongodb/docker-compose.yml stop
```

提交 `hw9-submission.zip`。共 10 个文件，包含实验报告、部署配置、JavaScript、截图脚本、两份原始输出与两张 PNG。教学笔记留在 `docs/`。停止容器会保留实验数据，下次执行 `up -d --wait` 可继续。

## 4. 常见问题

| 现象 | 排查方法 |
| --- | --- |
| 宿主机提示找不到 mongosh | 用 `docker compose exec mongo mongosh` 进入容器 |
| `27017` 被占用 | 看 `docker compose ps`。如另有 MongoDB 在运行，可把映射左边改为 `127.0.0.1:27019`，容器内部仍用 27017 |
| 查询返回空 | 在 mongosh 检查 `db.getName()`，确认库名及 `bookId` 是数值 4 |
| 没有 Chrome | 使用 1B 直接演示。装好 Chrome 后执行 `python3 scripts/render_evidence.py` 即可重新截图 |
| 断言的评论数不等于 6 | 用上面的明细查询检查是否额外写入了 4 号书的评价。脚本只更新固定主键的样本，不清空其他文档 |

---

# 第二部分　作业要求与 5 个评分点

题目背景提到了购物车。具体交付项集中在图书评价、嵌套回复和按书统计，因此沿用书城的图书编号，在独立库中完成实验。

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

## 2.2 插入样本　1 分

核心写入逻辑如下。

```javascript
reviews.bulkWrite(samples.map(doc => ({
  replaceOne: { filter: { _id: doc._id }, replacement: doc, upsert: true }
})))
```

`map` 为每个样本生成一条写操作。按主键查找，找到就整体替换，没找到就插入。这样重跑同一批样本不会增加总数。若直接改了样本文档的回复，重跑时这些改动也会被样本覆盖。

前五条都含非空回复。第六条故意保留低分和空数组，第七条是书号 3 的《活着》，有 5 分和 1 条回复。两个对照分别验证空数组和书号过滤。

## 2.3 按书过滤　1 分

```javascript
{ $match: { bookId: 4 } }
```

输入 7 条，输出 6 条。写入时已对 `bookId` 建立普通索引。放在管道开头可以让数据库先筛掉其他书，两个分支都会得到相同的目标数据。漏掉这一步会把别的书的回复计入总数。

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

## 2.6 课堂演示顺序

1. `findOne` 展示正文和子文档，再给出 7、6、5 三个计数。
2. 展示明细表，手算 24 ÷ 6 和 9 条回复。
3. 演示直接展开后均分变成 4.67，指出哪位读者的评分消失了。
4. 打开正确管道，分别指出 `$match`、`$group`、`$unwind`，最后对比截图和实时结果。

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

只能让空数组对应的文档留下来。含三条回复的那条 5 分评论仍会出现三次。若直接对保留行数求和，还会把那条空数组算成一次回复。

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
