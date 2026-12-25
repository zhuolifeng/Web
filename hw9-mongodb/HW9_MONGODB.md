# 作业 9　MongoDB 图书评价与回复统计

在本地 MongoDB 8.0.40 的 `bookstore_hw9.reviews` 中，书城 4 号书《三体（全集）》有 **6 条评价，平均 4 分，共 9 条回复**。

## 运行

从本目录启动 Docker Compose。容器提供 MongoDB 和 mongosh，端口只映射到本机。自动截图另需 Python 3 和 Chrome 或 Chromium。

```bash
./scripts/run_all.sh
```

也可以直接在终端复现写入和查询。

```bash
docker compose up -d --wait
docker compose exec -T mongo mongosh --quiet --file /hw9/01_seed.js
docker compose exec -T mongo mongosh --quiet --file /hw9/02_aggregate.js
```

## 数据与管道

[写入脚本](scripts/01_seed.js) 给每条评论分配独立的 `_id`，用 `bookId` 关联图书。`reviewer`、`rating`、`text` 分别表示评论人、分数和正文。`replies` 内嵌回复人和回复内容。首次批量写入 7 条，重跑按相同主键更新。

| 书号 | 评分 | 各条评价的回复数 | 作用 |
| --- | --- | --- | --- |
| 4 | 5、4、5、3、5、2 | 3、1、2、1、2、0 | 五条带回复，一条没有回复 |
| 3 | 5 | 1 | 检查其他书的评价是否被排除 |

[完整管道和断言](scripts/02_aggregate.js) 先用 `$match` 筛出 4 号书，再用 `$facet` 把相同的六条评论交给两条分支。

- `scores` 用 `$group` 按书分组，用 `$avg` 计算 24 ÷ 6 = 4，`$sum` 统计评论数。
- `replies` 用 `$unwind` 展开数组，再用 `$count` 统计 3 + 1 + 2 + 1 + 2 + 0 = 9。这样多条回复不会增加某个评分的权重。
- `$project` 合并结果。有评价但全无回复时，`$ifNull` 将回复总数补为 0。没有评价时没有评分分组，返回空列表。

## 实验记录

截图由 [render_evidence.py](scripts/render_evidence.py) 读取同名 mongosh 原始输出并用 Chrome 渲染。可对照 [写入记录](evidence/01_seed.txt) 和 [查询记录](evidence/02_aggregate.txt)。

![首次写入及内嵌回复](evidence/01_seed.png)

![聚合管道与运行结果](evidence/02_aggregate.png)
