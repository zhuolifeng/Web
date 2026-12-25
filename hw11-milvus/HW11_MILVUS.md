# 作业 11　书城 AI 语义搜书

输入 **输掉祖产后怎样熬过苦难**，原关键词接口返回空列表。语义接口把余华的《活着》排在第一位，余弦相似度为 **0.3952**。查询与该书入库的四个文本字段没有一个相同的汉字。[验证记录](evidence/api-check.txt) 同时包含原文、分数和详情查询结果。

![无字面重合时的检索结果](evidence/02-semantic.png)

## 复现

提交包按原工程路径保留本次涉及的源码、脚本、数据和截图。完整页面在原书城工程中运行。只有压缩包时，也能用随附的 12 本书快照独立建库。

### 在原书城运行

环境为 Docker Compose、Python 3.12、JDK 17+、Maven 和 Node.js。首次启动需下载容器镜像、Python 依赖及约 95 MB 的模型权重。从工程根目录执行以下命令。

```bash
bash hw11-milvus/scripts/run_all.sh
```

脚本启动独立的 MySQL、Redis、Kafka、Milvus 和 Attu，然后运行 BGE、Spring Boot 的 `hw11` 配置并批量入库。等终端打印「已就绪」，在另一个终端执行以下命令。

```bash
python3 hw11-milvus/scripts/verify_api.py
cd frontend
# 首次安装前端依赖时执行 npm ci
npm start
```

打开 [AI 语义搜书](http://localhost:3000/semantic-search)，无需登录。点击示例或自行输入描述，点击结果进入原有详情页。演示结束后分别用 Ctrl+C 停止前端和启动脚本，在工程根目录执行 `docker compose -f hw11-milvus/docker-compose.yml down`。数据保存在独立命名卷。

### 只用提交包复现向量库

在解压目录执行。BGE 启动后保持终端运行。

```bash
cd hw11-milvus
docker compose up -d --wait milvus attu
bash scripts/setup.sh
~/.cache/bookstore-hw11/venv/bin/python scripts/embedding_server.py
```

第二个终端从解压目录执行下面的命令。[sample-books.json](sample-books.json) 从演示书城接口导出，仅保留入库所需字段。

```bash
~/.cache/bookstore-hw11/venv/bin/python hw11-milvus/scripts/index_books.py --sample
```

进入 [Attu](http://localhost:8111)，地址填写 `milvus:19530`，数据库选择 `default`。查看 `book_vectors` 的 Schema 和数据页。结束后停止 BGE，并在解压目录执行 `docker compose -f hw11-milvus/docker-compose.yml down`。

## 建库与向量化

[Compose](docker-compose.yml) 启动 Milvus Standalone 2.5.16，采用内嵌 etcd、本地存储和持久卷。为了让这批小样本也能实际建索引，[配置](milvus-user.yaml) 把封存段的建索引行数阈值设为 1。

[入库脚本](scripts/index_books.py) 正常运行时调用书城 `GET /api/v1/books`，包括原工程 8 本和 [hw11-books.sql](../backend/src/main/resources/hw11-books.sql) 增加的 4 本，覆盖 7 类。每本用换行拼接书名、作者、分类、简介。价格去掉货币符号后转成数值。

[模型服务](scripts/embedding_server.py) 通过 ONNX Runtime 在本机运行 [BGE-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)，使用固定版本的 [ONNX 文件](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)，取首位隐藏状态并做 L2 归一化。书目和查询共用模型，仅查询增加检索指令。

| 字段 | 类型 | 用途 |
| --- | --- | --- |
| book_id | Int64，主键 | 复用书城 ID，关闭自动生成 |
| title、category | VarChar | 核对标题，按类别精确筛选 |
| price | Double | 按最高价过滤，单位为元 |
| embedding | FloatVector(512) | HNSW 索引，COSINE 度量，M 为 16，efConstruction 为 128 |

[首次导入](evidence/index-books.txt) 的 12 条向量均已建好索引，状态为 Finished。[重新导入](evidence/reindex.txt) 后，按主键查询仍可见 12 本书。更新会留下待合并的旧版本，因此第二次的索引统计为 24 行。

![Attu 集合字段与 HNSW 索引](evidence/01-attu-index.png)

![Attu 中的书目、标量和向量](evidence/01b-attu-data.png)

## 接口与页面

`GET /api/v1/books/semantic-search` 接收必填的 `q` 和可选的 `category`、`maxPrice`、`topK`。默认返回 3 本，最多 20 本。错误参数返回 400，模型或向量库不可用时返回 503。

- [Controller](../backend/src/main/java/com/bookstore/semantic/SemanticSearchController.java) 接收参数。[Service](../backend/src/main/java/com/bookstore/semantic/SemanticSearchService.java) 校验分类、价格与 K 值，组合标量条件。
- [SemanticClient](../backend/src/main/java/com/bookstore/semantic/SemanticClient.java) 通过 RestTemplate 实时请求模型，再向 Milvus 发起带 filter 的 Top-K 搜索，`ef=64`。按相似度顺序保留书号，批量查询 MySQL 补全页面字段，排除已下架或价格、分类已不符合条件的书。
- [前端页面](../frontend/src/pages/SemanticSearchPage.js) 通过 [bookService](../frontend/src/services/bookService.js) 提交条件，展示书名、作者、简介、价格和原始余弦分数。点击卡片跳转至 `/book/{bookId}`，浏览器返回时从 URL 恢复检索条件。
- 当前采用批量同步。书目新增或变更后重新运行入库脚本。下架的书由 MySQL 回查排除，旧向量尚未自动删除。

例子中，计算机技术类的最高价为 128 元，第一名是《数据密集型应用系统设计》。把价格上限降至 100 元、K 改为 1，返回《算法图解》。两次调用的完整结果见[接口记录](evidence/api-check.txt)。

![按分类和价格筛选技术书](evidence/04-filters.png)

![从首张卡片进入《活着》详情](evidence/03-detail.png)
