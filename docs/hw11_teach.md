# 作业 11 讲解　Milvus 向量检索与书城「AI 语义搜书」

> 先打开[搜书结果](../hw11-milvus/evidence/02-semantic.png)。把「输掉祖产后怎样熬过苦难」和《活着》的简介放在一起读。你能看出「输掉祖产」对应「赌光了家业」，但是逐字比较，双方连一个汉字都没有重复。
>
> 第一部分按终端给出复现命令，第二部分对照作业的 5 个评分点，第三部分准备答辩追问。除特别说明外，命令从工程根目录执行。

## 先记住三组结果

| 我输入了什么 | 条件 | 实测结果 |
| --- | --- | --- |
| 输掉祖产后怎样熬过苦难 | 全部分类，K = 3 | 《活着》0.3952，《流浪地球》0.2942，《百年孤独》0.2898 |
| 大脑怎样做决定 | K = 1 | 《思考，快与慢》0.5094 |
| 想看一本关于分布式系统底层原理的经典技术书 | 计算机技术，最高 128 元，K = 3 | 《数据密集型应用系统设计》0.5795，《算法图解》0.4919，《计算机网络：自顶向下方法》0.4426 |

建议重点讲第一组和第三组。第一组能解释语义检索的价值，第三组能用一次改价验证过滤发生的时机。现场数字以实际返回为准，页面显示四位小数。完整记录见 [api-check.txt](../hw11-milvus/evidence/api-check.txt)。

---

# 第一部分　全流程运行命令

## 0. 工程位置与前置检查

```bash
cd /Users/zhuolifeng/work_dir/Web
docker version
docker compose version
python3.12 --version
java -version
mvn -v
node -v
npm -v
lsof -nP -iTCP -sTCP:LISTEN | grep -E ':(3000|8080|8111|8112|13311|16311|19092|19530) '
```

本次采用作业中的方案 A。Docker Desktop 运行 Milvus、Attu、MySQL、Redis 和 Kafka。Spring Boot、模型服务和 React 在本机运行。第一次需要联网下载依赖、容器镜像和模型。模型缓存目录为 `~/.cache/bookstore-hw11/model`，后续推理在本机完成，不需要 API Key。

| 本机端口 | 进程或服务 | 为什么需要它 |
| ---: | --- | --- |
| 3000 | React | 输入描述、筛选、查看结果和详情 |
| 8080 | Spring Boot | 普通查询和语义接口的统一入口 |
| 8111 | Attu | 查看集合、字段、加载状态和书目 |
| 8112 | BGE 中文模型 | 将一批书目或一条查询编码为 512 维向量 |
| 19530 | Milvus | Python 用客户端写入，Spring 用 REST 搜索 |
| 13311 | MySQL | 容器内 3306，保存书城演示库 `bookstore_hw11` |
| 16311 | Redis | 容器内 6379，沿用作业 7 的详情缓存 |
| 19092 | Kafka | 原书城启动时加载作业 5 的订单监听器 |

这套端口让已有的 MySQL 3306 和 Redis 6379 可以保持原样。确认 8080 上没有另一份书城。对旧版后端运行入库脚本，读到的可能只有原来的 8 本。作业 10 的 Neo4j 只用于好友推荐，本次无需启动。

## 1A. 快速启动，一个脚本完成

想逐条执行命令，直接看 1B。8080 或 8112 已有服务响应时，脚本会提示并退出，先按 1B 第 2 步处理。

**终端 A** 执行下列命令，看到「已就绪」后保持运行。

```bash
bash hw11-milvus/scripts/run_all.sh
```

[run_all.sh](../hw11-milvus/scripts/run_all.sh) 依次准备 Python 环境，等待 Compose 就绪，用 Maven 编译后端，启动模型和书城，轮询健康接口，最后从书城读取数据并批量入库。脚本默认使用 `python3.12`，若装在其他位置，可先把该解释器的绝对路径赋给环境变量 `HW11_PYTHON`。

**终端 B** 核对 API，再启动前端。

```bash
cd /Users/zhuolifeng/work_dir/Web
python3 hw11-milvus/scripts/verify_api.py
cd frontend
# 第一次安装前端依赖时执行 npm ci
npm start
```

打开 [AI 语义搜书](http://localhost:3000/semantic-search)。首页关键词框下面和左侧菜单都能进入，不必登录。脚本最后出现 `PASS` 表示本次样本的关键词对照、详情、排序、过滤、空结果和错误参数均通过。

**只解压了提交包**时，可以独立演示向量化和建库。参照[提交说明](../hw11-milvus/HW11_MILVUS.md) 的 `--sample` 步骤。原工程完整运行与样本导入任选一套，避免重复占用 8112。

## 1B. 分步启动，逐条命令演示

已经执行 1A 的同学直接跳到第 2 节。下面把 `run_all.sh` 拆成单条命令，共用三个终端，另留一个给前端。

### 终端 A　准备环境，启动模型

**第 1 步**　进入工程目录。

```bash
cd /Users/zhuolifeng/work_dir/Web
```

**第 2 步**　检查 8080。没有输出就跳过。若仍是前几次作业的后端，确认后用 `kill <PID>` 停掉，否则页面可能只有 8 本书。

```bash
lsof -nP -iTCP:8080 -sTCP:LISTEN
```

**第 3 步**　启动 Milvus 和 Attu。

```bash
docker compose -f hw11-milvus/docker-compose.yml up -d --wait milvus attu
```

**第 4 步**　启动书城需要的 MySQL、Redis 和 Kafka。

```bash
docker compose -f hw11-milvus/docker-compose.yml up -d --wait mysql redis kafka
```

**第 5 步**　查看状态，应有 5 个容器在运行。

```bash
docker compose -f hw11-milvus/docker-compose.yml ps
```

**第 6 步**　创建 Python 环境，只需第一次执行。

```bash
python3.12 -m venv ~/.cache/bookstore-hw11/venv
```

**第 7 步**　安装依赖，只需第一次执行。下面的命令不走代理，只影响这一条命令。

```bash
env -u http_proxy -u https_proxy -u all_proxy -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY NO_PROXY='*' \
  uv pip install --python ~/.cache/bookstore-hw11/venv/bin/python -r hw11-milvus/requirements.txt
```

直连较慢时，在末尾加上 `--default-index https://pypi.tuna.tsinghua.edu.cn/simple`。

**第 8 步**　启动模型。看到 `BGE ready at http://127.0.0.1:8112` 后保持终端运行。

```bash
~/.cache/bookstore-hw11/venv/bin/python hw11-milvus/scripts/embedding_server.py
```

第一次启动会从 huggingface.co 下载约 95 MB。连不上时，先从镜像站直连下载这两个文件，再执行第 8 步。

```bash
mkdir -p ~/.cache/bookstore-hw11/model
REPO=https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781
curl --noproxy '*' -fL -o ~/.cache/bookstore-hw11/model/tokenizer.json $REPO/tokenizer.json
curl --noproxy '*' -fL -o ~/.cache/bookstore-hw11/model/model.onnx $REPO/onnx/model.onnx
```

### 终端 B　启动后端

**第 9 步**　打包。后端代码没有改动时可以跳过。

```bash
cd /Users/zhuolifeng/work_dir/Web
mvn -q -f backend/pom.xml -DskipTests package
```

**第 10 步**　用 `hw11` 配置启动，看到 `Started ... in ... seconds` 后保持终端运行。

```bash
java -jar backend/target/bookstore-backend-0.0.1-SNAPSHOT.jar --spring.profiles.active=hw11
```

`hw11` 配置将数据源、缓存和订单连接切到本次独立端口。启动后在 `data.sql` 的八本书基础上加入四本，原来的 1 至 8 号书保留原 ID。

### 终端 C　入库和验证

**第 11 步**　进入目录，并让本机请求绕过代理。

```bash
cd /Users/zhuolifeng/work_dir/Web
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
```

**第 12 步**　测试模型。期望长度为 512，范数接近 1，最后是前 5 个数。

```bash
curl -fsS http://127.0.0.1:8112/embed \
  -H 'Content-Type: application/json' \
  -d '{"texts":["输掉祖产后怎样熬过苦难"],"query":true}' |
  python3 -c 'import json,sys,math; v=json.load(sys.stdin)["vectors"][0]; print(len(v), math.hypot(*v), v[:5])'
```

**第 13 步**　检查书城书目，应有 12 本、7 类。

```bash
curl -fsS http://127.0.0.1:8080/api/v1/books |
  python3 -c 'import json,sys; b=json.load(sys.stdin)["data"]; print(len(b), sorted({x["category"] for x in b}))'
```

**第 14 步**　建集合、建索引、向量化并入库。

```bash
~/.cache/bookstore-hw11/venv/bin/python hw11-milvus/scripts/index_books.py
```

重点核对 `upsert_count = 12`、`visible rows = 12`、`Loaded` 和 `Finished`，可对照[首次输出](../hw11-milvus/evidence/index-books.txt)。脚本对每条向量检查长度及范数。

**第 15 步**　验证全部接口场景，最后一行应以 `PASS` 开头。

```bash
python3 hw11-milvus/scripts/verify_api.py
```

### 终端 D　前端与页面

**第 16 步**　启动前端。3000 端口已有本工程前端时跳过。

```bash
cd /Users/zhuolifeng/work_dir/Web/frontend
npm start
```

**第 17 步**　在终端 C 打开 Attu 和搜书页面，然后按第 2 至 5 节演示。

```bash
open http://localhost:8111
open http://localhost:3000/semantic-search
```

**下次演示**时跳过第 6、7 步。数据卷仍在的话，第 14 步也可以跳过。重复执行不会出现重复的书，只是索引统计行数可能变大，原因见第 2 节。

## 2. 在 Attu 里检查索引

进入 [Attu](http://localhost:8111)，连接地址填 `milvus:19530`，数据库选 `default`，保留本地实验默认的无认证连接。单击 default，然后选 `book_vectors`。

1. 在 [Schema 页](../hw11-milvus/evidence/01-attu-index.png) 指出绿色「已加载」、主键 `book_id`、`price` 的 Double 类型和最下面的 `FloatVector(512)`。
2. 读出索引类型 `HNSW(COSINE)`，右侧有 `M:16` 和 `efConstruction:128`。集合加载和索引构建是两件事，脚本分别查询了状态。
3. 切到[数据页](../hw11-milvus/evidence/01b-attu-data.png)。查看 3 号《活着》和 9 号《数据密集型应用系统设计》。在查询栏输入下面的表达式，点击查询。

```text
category == "计算机技术" and price <= 100
```

对应书号为 10 和 11。数据页只验证筛选后的集合，想知道哪本更符合「分布式系统」，还要看下一节按向量得分排序的结果。

如果想证明重复导入后不会出现两份同一本书，可以在原工程根目录重复执行入库命令，再按主键读取可见记录。

```bash
PY="$HOME/.cache/bookstore-hw11/venv/bin/python"
"$PY" hw11-milvus/scripts/index_books.py
"$PY" - <<'PY'
from pymilvus import MilvusClient
db = MilvusClient(uri="http://127.0.0.1:19530")
rows = db.query("book_vectors", filter="book_id > 0",
                output_fields=["book_id", "title"], consistency_level="Strong")
ids = sorted(row["book_id"] for row in rows)
print(len(rows), len(set(ids)), ids)
print(db.describe_index("book_vectors", "embedding_hnsw"))
db.close()
PY
```

本次[第二次导入](../hw11-milvus/evidence/reindex.txt)仍可读到 12 条、12 个不同书号，索引统计却出现 24。旧版本可能留在存储段中等待合并。答辩时用查询结果解释当前用户实际可见的记录数。

## 3. 用同一句话对照两种检索

另开终端，下面三个命令在同一终端执行。

```bash
API=http://127.0.0.1:8080/api/v1
Q='输掉祖产后怎样熬过苦难'
curl -fsSG "$API/books" --data-urlencode "keyword=$Q" | python3 -m json.tool --no-ensure-ascii
curl -fsSG "$API/books/semantic-search" --data-urlencode "q=$Q" --data topK=3 |
  python3 -m json.tool --no-ensure-ascii
curl -fsS "$API/book/3" | python3 -m json.tool --no-ensure-ascii
```

第一条成功返回空数组。第二条的首条记录有 `bookId=3`，`score≈0.395179`。第三条能读到相同的书名、作者和价格。如果老师追问普通接口原本就没有查简介怎么办，可以打开 [verify_api.py](../hw11-milvus/scripts/verify_api.py)。它把标题、作者、分类、简介拼起来，再和查询做字符集合交集，实测交集也为空。

## 4. 验证最高价和 Top-K 的先后关系

```bash
URL=http://127.0.0.1:8080/api/v1/books/semantic-search
for price in 128 100 0; do
  echo "最高价 $price 元"
  curl -fsSG "$URL" --data-urlencode 'q=想看一本关于分布式系统底层原理的经典技术书' \
    --data-urlencode 'category=计算机技术' --data "maxPrice=$price" --data topK=1 |
    python3 -c 'import json,sys; print([(x["title"],x["price"],x["score"]) for x in json.load(sys.stdin)["data"]])'
done
```

| 最高价 | 预期首本 | 能说明什么 |
| ---: | --- | --- |
| 128 | 9 号，128 元 | 边界用小于等于，128 元可入选 |
| 100 | 11 号，49 元 | 9 号超出预算，符合条件的图书仍可填上唯一名额 |
| 0 | 空列表 | 0 是有效上限，省略参数才表示不限价 |

如果先取全库第一名，再用 Java 删掉超过 100 元的书，第二次会返回空数组。实测拿到 11 号，结合请求中的 `filter` 就能定位筛选发生在哪一层。

## 5. 页面、回归验证与收尾

点击首页下方的「试试 AI 语义搜书」，输入第一组描述，查看首本卡片后点进[详情页](../hw11-milvus/evidence/03-detail.png)。用浏览器返回，检查 URL、输入框和结果是否恢复。接着输入技术书示例，选「计算机技术」和 128 元，核对[筛选截图](../hw11-milvus/evidence/04-filters.png)。把最高价降到 100 元，观察第一本书变化。

```bash
cd /Users/zhuolifeng/work_dir/Web
mvn -f backend/pom.xml -Dtest=SemanticSearchServiceTest test
(cd frontend && CI=true npm test -- --watchAll=false --runInBand SemanticSearchPage)
python3 -B scripts/package_hw11_hw12.py 11
unzip -t hw11-submission.zip
```

提交根目录的 `hw11-submission.zip`。打包脚本复用了上次作业的校验方法。[清单](../scripts/package_hw11_hw12.py) 保留源码、配置、模型调用脚本、书目快照、实验报告和截图。讲解稿保留在 docs 中。模型、JAR、node_modules、数据卷和个人账号配置都不进入压缩包。

快速启动时，分别在 A 和 B 按 Ctrl+C。分步启动时，分别停止 React、Java 和 Python。最后执行以下命令。

```bash
docker compose -f hw11-milvus/docker-compose.yml down
```

该命令保留命名卷。下次启动仍可看到上一次的书城数据。

## 6. 常见问题

| 现象 | 排查方法 |
| --- | --- |
| Attu 连不上 | 浏览器打开 8111。Attu 容器通过 `milvus:19530` 连接，主机 Python 才用 `127.0.0.1:19530` |
| 只能查到 8 本 | 访问 `/api/v1/books`，核对启动参数 `--spring.profiles.active=hw11`，以及 8080 是否仍是旧进程 |
| 模型首次启动很慢 | 查看下载日志和 `~/.cache/bookstore-hw11/model`，等待 `/health` 通过。权重和分词器都有 SHA-256 校验 |
| 搜索返回 503 | 先访问 8112 的 `/health`，再看 Attu 加载状态和 Spring 日志。未建库时执行入库脚本 |
| `run_all.sh` 提示已有服务在响应 | 8080 或 8112 被占用。用 `lsof -nP -iTCP:8080 -sTCP:LISTEN` 找到进程，确认后停掉 |
| 安装依赖或下载模型失败 | 按 1B 第 7、8 步绕过代理，或改用镜像站 |
| 提示「模型校验失败」 | 文件没有下载完整。删除提示中的文件后重新下载 |
| 本机请求返回代理错误 | 执行 `export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost` |
| 400 或无结果 | 400 先查空白描述、K 值和价格格式。200 加空数组可以先清掉价格、分类限制 |
| 命中书目与当前价格不符 | 管理员修改书目后重新运行 `index_books.py`。如果书刚降价，旧的索引价格可能仍使它在筛选阶段被排除 |

---

# 第二部分　作业要求与 5 个评分点

## 2.0 文件速查与调用链

被问到「这个功能在哪个文件」时，先看这张表。

| 作业要求 | 文件 | 位置 |
| --- | --- | --- |
| 准备向量数据库环境 | [docker-compose.yml](../hw11-milvus/docker-compose.yml) | `milvus` 和 `attu` 两个服务 |
| 环境的补充配置 | [embedEtcd.yaml](../hw11-milvus/embedEtcd.yaml)、[milvus-user.yaml](../hw11-milvus/milvus-user.yaml) | 内嵌 etcd，小样本建索引 |
| 数据结构、元数据与维度 | [index_books.py](../hw11-milvus/scripts/index_books.py) | `prepare()` 前半段，`DIM = 512` 在文件开头 |
| HNSW 索引与 COSINE | index_books.py | `prepare()` 后半段 |
| 调用模型生成向量 | [embedding_server.py](../hw11-milvus/scripts/embedding_server.py) | `Encoder.encode()` |
| 拼接图书文本，请求模型 | index_books.py | `encode()` |
| 元数据与向量批量写入 | index_books.py | `main()` 中的 `client.upsert()` |
| 暴露 REST API | [SemanticSearchController.java](../backend/src/main/java/com/bookstore/semantic/SemanticSearchController.java) | `search()` |
| 校验、过滤条件、回查 MySQL | [SemanticSearchService.java](../backend/src/main/java/com/bookstore/semantic/SemanticSearchService.java) | `search()` |
| 实时向量化与 Top-K 检索 | [SemanticClient.java](../backend/src/main/java/com/bookstore/semantic/SemanticClient.java) | `search()` 中的两次 `post()` |
| 搜索页面和卡片 | [SemanticSearchPage.js](../frontend/src/pages/SemanticSearchPage.js) | `submit()`、`useEffect`、`Results` |

**入库链路**，演示前执行一次。

```text
index_books.py main()
  → GET :8080/api/v1/books        读取 12 本书
  → prepare()                     建集合、建 HNSW 索引、加载到内存
  → encode() → POST :8112/embed   拼接文本，得到 512 维向量
  → client.upsert()               元数据和向量批量写入 Milvus
```

**查询链路**，每次搜索都会执行。

```text
SemanticSearchPage.submit()                    搜索条件写入 URL
  → useEffect                                  发现 URL 变化
  → bookService.semanticSearch() → http.get()  发出 GET 请求
  → SecurityConfig                             该接口免登录
  → SemanticSearchController.search()          接收参数
  → SemanticSearchService.search()             校验，拼 filter
  → SemanticClient.search()
      ① POST :8112/embed                       查询文本 → 512 维向量
      ② POST :19530/v2/vectordb/entities/search
                                               Top-K + filter → 书号和相似度
  → BookRepository.findAllById()               回 MySQL 补全图书信息
  → setBooks() → Results                       渲染卡片
  → 点击 Link → /book/3 → BookDetailPage       打开原有详情页
```

## 2.1 向量库、字段和索引　1 分

配置从 [docker-compose.yml](../hw11-milvus/docker-compose.yml) 开始读。Milvus Standalone 2.5.16 用内嵌 etcd 管理元数据，数据写入命名卷。Attu 是可视化管理工具，关掉 Attu 后 Spring 仍可直接请求 Milvus。

**milvus 服务**是数据库本体，用 `milvus run standalone` 把所有组件放在一个进程里运行。

| 配置 | 作用 |
| --- | --- |
| `ETCD_USE_EMBED: "true"` | 在 Milvus 内部运行 etcd，不另开容器 |
| `ETCD_DATA_DIR`、`ETCD_CONFIG_PATH` | etcd 的数据目录，以及读取 `embedEtcd.yaml` |
| `COMMON_STORAGETYPE: local` | 向量和索引文件存本地磁盘，不需要 MinIO |
| `milvus-data` 命名卷 | 删除容器后数据仍在 |
| `127.0.0.1:19530:19530` | 只允许本机访问，Python 和 Spring Boot 都连这里 |
| `healthcheck` | 定期访问 `/healthz`，判断 Milvus 是否可用 |

**attu 服务**是网页客户端，本身不存数据，类似 MySQL 的 Navicat。

- `MILVUS_URL: milvus:19530` 使用服务名。容器里的 `localhost` 指 Attu 自己，因此不能写 `localhost`。
- `depends_on` 配合 `service_healthy`，等 Milvus 健康后再启动。
- `8111:3000` 把容器内的 3000 映射到本机 8111，避开前端端口。

**两个 YAML 文件**都以只读方式挂载进 Milvus 容器。

| 文件 | 内容 | 用途 |
| --- | --- | --- |
| [embedEtcd.yaml](../hw11-milvus/embedEtcd.yaml) | 监听地址 `127.0.0.1:2379`，保留最近 1000 个历史版本 | 配置内嵌 etcd。etcd 保存集合、字段和索引的定义，不保存向量。只在容器内部可访问，并定期清理历史版本 |
| [milvus-user.yaml](../hw11-milvus/milvus-user.yaml) | `minSegmentNumRowsToEnableIndex: 1` | 覆盖 Milvus 默认配置，让 12 本书的小数据段也建 HNSW 索引 |

[建库代码](../hw11-milvus/scripts/index_books.py) 的 `prepare` 定义了 `book_vectors`。把原来 MySQL 的一行书目信息和下面这张表对照起来看。

| 字段 | 类型 | 以《活着》为例 | 为什么这样设计 |
| --- | --- | --- | --- |
| book_id | Int64 主键 | 3 | 与书城 ID 相同，重复导入时可以更新 |
| title | VarChar | 活着 | 在控制台快速确认向量属于哪本书 |
| category | VarChar | 文学小说 | 分类是明确限制，直接精确比较 |
| price | Double | 35.00 | 数值比较才能正确处理 9、35、128 的大小关系 |
| embedding | FloatVector(512) | 512 个浮点数 | 同时代表标题、作者、类别与简介 |

`price` 原先是带人民币符号的展示字符串。脚本在写入前去符号、按十进制解析，再写入数值字段。这里用于筛选，结算系统一般会保留精确到分的十进制金额。

建集合的代码中，还有几个选项值得说明。

| 代码 | 含义 |
| --- | --- |
| `has_collection` | 集合不存在才创建，脚本可以重复运行 |
| `auto_id=False` | 主键由书城提供，不自动生成 |
| `enable_dynamic_field=False` | 只使用定义好的字段，结构固定 |
| `dim=512` | 由 BGE-small-zh 的输出决定，不一致就无法写入或检索 |
| `consistency_level="Strong"` | 写入成功后立刻能查到 |

作者和简介没有单独建字段。它们已经参与生成向量，页面展示时从 MySQL 读取。

索引部分按「没有索引就创建，读回配置核对，加载到内存」的顺序执行。集合加载后才能搜索。

```python
params.add_index(field_name="embedding", index_name=INDEX, index_type="HNSW",
                 metric_type="COSINE", params={"M": 16, "efConstruction": 128})
client.create_index(COLLECTION, params, timeout=120)
index = client.describe_index(COLLECTION, INDEX)   # 不是 HNSW + COSINE 就报错
client.load_collection(COLLECTION, timeout=120)
```

COSINE 比较两个向量的夹角，`cos(A, B) = A·B / (|A| × |B|)`，只看方向、不看长度。建索引和查询必须用同一种度量，所以 `SemanticClient.java` 里也写了 `COSINE`。

**索引怎么讲？** 可以把一本书想成向量空间中的一个点。HNSW 在多个层次上连接邻近的点。查询先在稀疏的高层接近目标区域，再逐层扩大局部探索，最后选出最相似的 K 本。这个过程属于近似最近邻检索，简称 ANN。

| 参数 | 本次值 | 生效阶段 | 作用 |
| --- | ---: | --- | --- |
| M | 16 | 建索引 | 控制图的连接规模，影响内存和可探索路径 |
| efConstruction | 128 | 建索引 | 影响为新点选择近邻时探索的候选规模 |
| ef | 64 | 搜索 | 控制搜索时保留的候选范围，本例高于最大 K 值 20 |
| topK | 默认 3 | 搜索 | 规定最多返回多少条给用户 |

小样本有一个容易忽略的细节。默认配置下，小段可能达不到建索引的行数门槛。本次在 [milvus-user.yaml](../hw11-milvus/milvus-user.yaml) 中将 `indexCoord.segment.minSegmentNumRowsToEnableIndex` 调到 1，整批结束后才 flush 一次。这样能在 12 本书上检查真实的索引构建结果。实际系统应根据写入规模、段大小和负载调参。

可对照 [Milvus 2.5 的集合定义](https://milvus.io/docs/v2.5.x/create-collection.md) 和 [HNSW 参数说明](https://milvus.io/docs/v2.5.x/hnsw.md)。

## 2.2 文本向量化和批量写入　1 分

书目来自 `GET /api/v1/books`。前八本来自书城原有数据，另外四本见 [hw11-books.sql](../backend/src/main/resources/hw11-books.sql)。演示时展开 [sample-books.json](../hw11-milvus/sample-books.json) 的 3 号书，与下面送进模型的原文对照。

```text
活着
余华
文学小说
《活着》讲述了农村人福贵悲惨的人生遭遇。福贵本是个阔少爷，可他嗜赌如命，终于赌光了家业，一贫如洗。
```

**为什么没有价格？** 用户说「预算 40 元」时，要求价格一定不超过 40 元。把数字写在文本里只会改变向量，无法保证预算。价格作为独立的元数据进入过滤表达式。分类同时进入文本和元数据，既提供类型信息，也能执行硬性限制。

打开 [embedding_server.py](../hw11-milvus/scripts/embedding_server.py) 里的 `Encoder.encode`，按以下四步讲。

1. 分词器生成输入编号、注意力掩码和分段编号。长度上限为 512 个 token，批内短文本会补齐。
2. ONNX Runtime 执行 [BGE-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)。本机使用固定版本的 [ONNX 导出文件](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)。
3. `[:, 0, :]` 为每条文本取首位置 CLS 的隐藏状态，得到每条 512 个浮点数。再除以向量的 L2 范数，得到单位向量。
4. 书目使用原文。自然语言查询会带上 BGE 的中文检索指令。两边使用相同模型、分词器和池化方式。

这里出现两次 512。一个表示输入最多保留多少个 token，另一个表示输出的特征维数。输入只有五个字也会输出 512 维。

回到 [index_books.py](../hw11-milvus/scripts/index_books.py)，`encode` 把结果与原始书目逐条对应。每批最多 16 本，因此本次 12 本一次完成。使用 `upsert` 且保留书城主键，重复运行仍可按 3 号找到《活着》。

## 2.3 Spring Boot 接口、实时向量化与过滤　1 分

先从一条完整请求开始。

```text
GET /api/v1/books/semantic-search?q=想看一本关于分布式系统底层原理的经典技术书&category=计算机技术&maxPrice=100&topK=1
```

浏览器实际发送时会做 URL 编码。下面是各层的职责。

| 步骤 | 文件 | 关键操作 |
| --- | --- | --- |
| 1 | [SecurityConfig](../backend/src/main/java/com/bookstore/config/SecurityConfig.java) | 公开该 GET 接口，管理员写接口保持原有权限 |
| 2 | [Controller](../backend/src/main/java/com/bookstore/semantic/SemanticSearchController.java) | 绑定四个请求参数。数字格式错误返回 400 |
| 3 | [Service](../backend/src/main/java/com/bookstore/semantic/SemanticSearchService.java) | 拒绝空白、超长、非法分类、错误价格和越界 K 值，构造过滤表达式 |
| 4 | [Client](../backend/src/main/java/com/bookstore/semantic/SemanticClient.java) | 先调用 `/embed`，再通过 RestTemplate 调用 Milvus REST v2 |
| 5 | Service | 用返回的 ID 列表一次查询 MySQL，按向量库原顺序构造卡片数据 |
| 6 | Controller | 通过原有 `ApiResponse` 返回 200 和图书数组 |

对刚才的请求，下面是便于阅读的请求结构示意。实际的 `data` 含一条完整的 512 维浮点向量。

```text
POST /v2/vectordb/entities/search
collectionName    book_vectors
annsField         embedding
data              [查询向量]
filter            category == "计算机技术" and price <= 100
limit             1
outputFields      ["book_id"]
searchParams      {"metricType":"COSINE","params":{"ef":64}}
```

`filter` 随搜索请求送进 Milvus。先限制候选范围，再从符合条件的记录里找相似度高的书。参见 [Milvus 标量过滤](https://milvus.io/docs/v2.5.x/filtered-search.md)。最高价和书价均为数值，分类只允许受限字符。用户的自然语言只发送给模型，不参与表达式拼接。

**怎样对接 Milvus？** `SemanticClient` 用 `RestTemplate` 直接调用 REST API，没有引入 SDK。后端只需要搜索这一个操作，一次 HTTP 调用就够了，作业也允许这种方式。

- 两个地址默认指向本机，可用环境变量 `EMBEDDING_URL` 和 `MILVUS_URL` 修改。
- 连接超时 2 秒，读取超时 10 秒，依赖出问题时请求不会一直卡住。
- 查询向量每次搜索时现算，并检查是否为 512 维。`query: true` 让模型服务加上检索指令。
- Milvus 把余弦相似度放在 `distance` 字段，后端取出后作为 `score` 返回。

**过滤条件怎样生成？** Service 根据用户输入拼接表达式。分类名必须通过白名单正则，不允许引号，防止篡改表达式，道理与防 SQL 注入相同。

| 用户输入 | filter |
| --- | --- |
| 没有条件 | 空字符串 |
| `category=计算机技术` | `category == "计算机技术"` |
| 再加 `maxPrice=100` | `category == "计算机技术" and price <= 100` |

**接口约定**如下。路径中的 `/v1` 沿用书城现有风格。

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| q | 是 | 自然语言描述，1 至 300 字 |
| category | 否 | 图书分类，精确匹配 |
| maxPrice | 否 | 最高价，0 至 9999999，最多两位小数 |
| topK | 否 | 返回数量，默认 3，范围 1 至 20 |

| 状态码 | 情况 |
| --- | --- |
| 200 | 成功。没有匹配时返回空数组 |
| 400 | 描述为空、K 值越界、价格或分类不合法 |
| 503 | 模型服务或 Milvus 不可用 |

**为什么还要回 MySQL？** 向量索引负责找到相近的书号。卡片需要当前作者、价格、简介和封面。`findAllById` 一次批量取回它们，再按书号建表，遍历原始 hits 还原排序。MySQL 内已删除或已不符合筛选的图书会被跳过，可能使最终结果少于 K 本。

## 2.4 前端搜索与详情联动　1 分

从 [App.js](../frontend/src/App.js) 的 `/semantic-search` 路由进入 [SemanticSearchPage.js](../frontend/src/pages/SemanticSearchPage.js)。[首页](../frontend/src/pages/HomePage.js) 会把当前关键词带到语义页，[侧边栏](../frontend/src/components/Layout.js) 也有独立入口。

本次采用作业中的「独立检索区域」，页面控件与接口参数一一对应。

| 控件 | 参数 | 说明 |
| --- | --- | --- |
| 搜索框 | q | 必填，最多 300 字 |
| 图书分类 | category | 选项从书城图书列表去重得到 |
| 最高价 | maxPrice | 数字，最小 0，支持两位小数 |
| 最多显示 | topK | 1、3、5、10 或 20 本，默认 3 |

提交表单时先更新 URL，再由 `useEffect` 发请求。

```javascript
// submit()：条件相同就重新搜索，条件变化就更新 URL
if (next.toString() === params.toString()) setAttempt(a => a + 1);
else setParams(next);

// useEffect()：URL 或 attempt 变化时执行，active 用来忽略过期请求
bookService.semanticSearch(Object.fromEntries(params))
  .then(res => { if (active) setBooks(res.data); })
```

条件保存在 URL 中，所以从详情页返回、刷新页面或分享链接，都能恢复同一次搜索。Milvus 的 `book_id`、MySQL 的图书 ID 和详情路由的 `:id` 是同一个值，跳转时不需要转换。

- 搜索描述、分类、最高价和数量写入 URL。[bookService](../frontend/src/services/bookService.js) 负责构造请求，空值不传，输入 0 会原样传递。
- 卡片保留接口排名，显示余弦相似度、书名、作者、简介和现价。点击 `Link` 跳到 `/book/3` 等原有详情路由。
- 组件在新查询或离开页面时停止接收旧请求的结果。请求中有加载状态，空列表提示放宽条件，模型故障显示重试按钮。
- 绿色说明由 `noSharedHan` 动态计算。它取查询中的汉字，检查首本书的四个文本字段。该判断只影响提示，不影响检索或排序。

## 2.5 提交材料和演示　1 分

| 想证明的内容 | 对应证据 |
| --- | --- |
| 集合与索引已准备好 | [Attu Schema](../hw11-milvus/evidence/01-attu-index.png)、[索引状态](../hw11-milvus/evidence/index-books.txt) |
| 元数据与向量确实写入 | [Attu 数据页](../hw11-milvus/evidence/01b-attu-data.png) |
| 无字面重合仍能命中 | [前端运行图](../hw11-milvus/evidence/02-semantic.png)、[接口对照](../hw11-milvus/evidence/api-check.txt) |
| 可以打开真实书城详情 | [《活着》详情](../hw11-milvus/evidence/03-detail.png) |
| 价格与分类生效 | [筛选结果](../hw11-milvus/evidence/04-filters.png)、[服务测试](../backend/src/test/java/com/bookstore/semantic/SemanticSearchServiceTest.java)、[页面测试](../frontend/src/__tests__/SemanticSearchPage.test.js) |

### 两分钟答辩顺序

1. **前 25 秒**，在 Attu 看 12 本书、512 维、HNSW 和 COSINE。指出 3 号主键。
2. **接着 35 秒**，普通接口查「输掉祖产后怎样熬过苦难」得到空数组。切到语义页查同一句话，读出第一名、分数和简介，再点一次详情。
3. **接着 35 秒**，输入分布式系统的例子，K 固定为 1，先后设 128 和 100 元，解释为什么第二次还有结果。
4. **最后 25 秒**，展示 Client 的两次 POST 和 Service 的批量回查，说明书目更新后需要同步索引。

---

# 第三部分　延伸问答

## Q1　0.3952 是有 39.52% 的概率喜欢这本书吗？

这个数表示两个向量的方向有多接近。余弦相似度等于点积除以两个向量的长度乘积，范围为 −1 到 1。对已经归一化的两个向量，点积就等于余弦值。它没有经过「用户是否喜欢」的概率校准，页面因此保留四位小数。

## Q2　为什么 Milvus 返回的字段叫 distance，却把大数放前面？

字段名需要结合度量方式解释。此次指标为 COSINE，值越高越相似。若换成欧氏距离 L2，距离越小越接近。前端沿用后端顺序，避免误排。

## Q3　为什么没有共同汉字还能匹配？

模型从训练语料中学到了表达之间的关联。「输掉祖产」和「赌光了家业」表达了相近的遭遇。模型将整段描述映射为向量，再用相对位置排序。一次成功只说明这个样本的召回效果，不能据此推断全部书目都能正确命中。

## Q4　老师给的例子一定会让《三体》排第一吗？

本次原句「讲述宇宙文明生存博弈的硬核科幻」返回《流浪地球》0.5428、《三体（全集）》0.5246 和《人类简史》0.4113。《三体》在前三名。模型、简介、候选书目都有影响。可以继续限定「科幻小说」观察第三本被排除。

## Q5　Top-K 一定返回 K 本好书吗？

K 规定上限。预算足够时，即使后几本关联较弱，它们仍可能进入结果。若希望低相关性时明确说「未找到」，可以先收集带人工相关性标记的查询，评估准确率和召回率，再为这套模型选择最低分。

## Q6　换成另一个 512 维模型，还可以沿用原向量吗？

不同模型学习的坐标含义可能不同。即使维数相等，原来的书目向量也需要和新查询模型重新对齐。实践中可以建立新集合，重新编码全部书目，用固定问题回归，确认后再切换流量。

## Q7　只有十二本书，直接逐本计算是不是更容易？

可以。当前样本的用途是展示数据建模、建索引、带条件检索和页面联动。要比较性能，应扩大书库，拿精确搜索的结果作为基准，再比较 HNSW 的 Recall@K、耗时和内存。本次没有声称十二本书就能测出明显的加速。

## Q8　上架、下架和改价怎么处理？

当前脚本对现存书目批量 upsert。删除后留在 Milvus 的旧 ID 会在回表时被跳过。可以用作业 5 学过的事件机制，在 MySQL 提交后把变更同步到队列。新增和更新调用 upsert，下架调用 delete，带上书号和版本以处理重复或乱序事件，再定期对账。

## Q9　和作业 10 的「好友在读」有什么区别？

好友推荐从当前用户出发，沿图中的好友关系寻找别人买过的书，用购买人数排名。语义搜书从当前输入出发，比较文字向量，匿名用户也能使用。两者最终都用书城 ID 回查 MySQL 并进入同一个详情页。

## Q10　能换成 bge-m3 吗？

可以。bge-m3 输出 1024 维，需要修改模型服务、入库脚本的 `DIM` 和后端的维度检查，再重建集合，重新编码所有图书。原有的 512 维集合不能直接沿用。

## Q11　为什么不用 Ollama 或在线 Embedding API？

作业只要求调用 Embedding 模型，列出的是可选方案。本次用 ONNX Runtime 在本机 CPU 上运行 BGE，不需要 API Key，下载模型后可以离线推理，图书和查询也不会发给外部服务。

## Q12　怎么用一句话收尾？

我把书名、作者、分类和简介编码成 512 维向量存入 Milvus，查询时实时编码用户描述，在预算和分类限制内按余弦相似度查找图书，再用书号关联书城当前的资料和详情页。
