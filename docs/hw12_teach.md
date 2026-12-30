# 作业 12 讲解　用 Docker Compose 一键部署书城库存中心

> 答辩先放[启动截图](../hw12-docker/evidence/01-compose.png)。三个容器都显示 healthy，宿主机访问库存详情得到 HTTP 200。再放[验证截图](../hw12-docker/evidence/02-api.png)，解释同一本书的库存为什么一直是 100，浏览次数却从 13 变成了 15。
>
> 第一部分给出运行、检查和停止命令，第二部分逐项对照 5 个评分点，第三部分是常见追问。实验目录为 [hw12-docker](../hw12-docker/)。

## 先记住这条请求的路线

```text
宿主机浏览器或 curl
    │  GET http://127.0.0.1:19001/api/inventory/4
    ▼
inventory:9001   Spring Boot 库存中心
    ├─ mysql:3306   SELECT title, price, stock ... WHERE book_id = 4
    └─ redis:6379   INCR inventory:views:4
    ▼
HTTP 200   bookId、title、price、stock、views
```

本次复用作业 6 的库存中心。4 号《三体（全集）》在作业 6 的库存样本中标价 168 元、初始库存 100。作业 11 使用主书城的演示数据，同一书号标价 89 元。两套作业连接不同的库，答辩时要按各自的 SQL 核对。

| 观察对象 | 本次实际结果 | 每次重跑会不会变化 |
| --- | --- | --- |
| 健康接口 | `{"status":"UP"}` | 依赖状态变化时可能改变 |
| 库存详情 | 书号 4，单价 168，库存 100 | 只查询时库存保持不变 |
| Redis 计数 | 截图中的 13 → 14 → 15 | 随访问次数累加，新卷从 0 开始 |
| 运行身份 | UID 10001，JRE 17 | Dockerfile 固定 |
| 镜像和应用包 | arm64 本机约 298 MB、42 MB | 基础镜像更新、架构或依赖变化会影响体积 |

---

# 第一部分　全流程运行命令

## 0. 环境与目录

```bash
cd /Users/zhuolifeng/work_dir/Web
docker version
docker compose version
lsof -nP -iTCP:19001 -sTCP:LISTEN
ls hw6-seata/inventory-service/src/main/java/com/bookstore/inventory
cd hw12-docker
docker compose config -q
docker compose config --services
```

如果是从提交包复现，先解压，在解压目录中进入 `hw12-docker`。保留旁边的 `hw6-seata` 目录，因为 Docker 构建会读取原库存微服务的 6 个 Java 源文件。压缩包已经包含这些文件，无需另外解压作业 6。预期服务列表里有 `mysql`、`redis` 和 `inventory`。

本机只需要 Docker Desktop 或带 Compose 插件的 Docker Engine。Java 和 Maven 在构建容器里运行，Python 3 仅用于辅助验证。首次构建要能下载 Maven 依赖和镜像。下文命令都在 `hw12-docker` 执行，直到打包小节返回工程根目录。

## 1A. 一键启动与截图

```bash
docker compose up -d --wait
docker compose ps
curl -i http://127.0.0.1:19001/api/inventory/4
```

`docker compose up -d` 是作业题目中 `docker-compose up -d` 对应的 Compose 插件写法。加上 `--wait`，命令会等三个服务都健康后才返回，随后的 curl 可以直接得到 HTTP 200。第一次会自动构建本地没有的库存服务镜像，并在空数据卷里建库建表。

**为什么要加 `--wait`？** 只写 `up -d` 时，Java 容器一启动命令就返回，此时 `ps` 显示 `health: starting`。实测 Tomcat 在容器启动约 2.4 秒后才监听 9001，立刻执行 curl 会得到 `curl: (52) Empty reply from server`。`depends_on` 只让 Java 等 MySQL 和 Redis，不会让终端等 Java。若想按题目原样只写 `up -d`，就等 `docker compose ps` 中的 inventory 变成 `healthy` 再请求。

截图时可以让终端只保留服务名、镜像、健康状态和端口，避免完整命令列占满窗口。

```bash
docker compose ps --format 'table {{.Name}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
curl -sS http://127.0.0.1:19001/actuator/health && echo
curl -i -sS http://127.0.0.1:19001/api/inventory/4 && echo
```

对照[控制台截图](../hw12-docker/evidence/01-compose.png)，先读三行容器状态，再指出 HTTP 200 和 JSON。`-i` 让 curl 输出响应头。`127.0.0.1:19001->9001/tcp` 表示从宿主机的 19001 进入 Java 容器的 9001。

也可以用浏览器直接打开[健康检查](http://127.0.0.1:19001/actuator/health)、[原库存列表](http://127.0.0.1:19001/api/inventory) 和 [4 号书详情](http://127.0.0.1:19001/api/inventory/4)。刷新详情会增加计数。

## 1B. 分步构建，适合解释 Maven 和 JRE

已经完成 1A 时可直接进入第 2 节。希望在课堂上展示构建日志时，按下面的顺序操作。

```bash
docker compose build inventory
docker compose images
docker image ls hw12-inventory
docker compose up -d --wait mysql redis
docker compose up -d --wait inventory
docker compose logs --tail 25 inventory
```

`docker image ls` 查看本地构建产物。`docker compose images` 查看已创建容器所用镜像，所以首次只完成 build 时可能还没有行。日志中应该能看到 `Started InventoryApplication` 和 Tomcat 监听端口 9001。

改了 Java 文件、POM 或 Dockerfile 后，运行下面的命令重建应用镜像。

```bash
docker compose up -d --build --wait
```

## 2. 证明两个依赖都参与了请求

### 方法一　运行自动验证

```bash
python3 scripts/verify.py
```

[验证脚本](../hw12-docker/scripts/verify.py) 先调用健康接口，然后从 MySQL 读取 4 号书的标题、价格和库存，记录 Redis 初始值，连续调用两次 HTTP 详情，最后再次读 Redis。脚本还检查不存在的书号、服务名解析、运行用户和构建工具。

可对照[原始输出](../hw12-docker/evidence/verify.txt)。截图前的一次请求已经使计数达到 13。连续两次调用返回 14 和 15，随后 Redis 读取结果为 15。另一次在完全独立的空卷上运行，结果为 0 → 1 → 2。判断标准是差值等于 2。执行期间避免在另一窗口刷新 4 号书。

### 方法二　手动演示 MySQL 和 Redis

**第一步**，进入 MySQL 容器执行只读查询。外层用单引号，使变量由容器里的 shell 展开。

```bash
docker compose exec -T mysql sh -c '
  MYSQL_PWD="$MYSQL_PASSWORD" mysql --default-character-set=utf8mb4 \
  -u "$MYSQL_USER" "$MYSQL_DATABASE" \
  -e "SELECT book_id, title, price, stock FROM inventory WHERE book_id = 4"
'
```

新卷应显示《三体（全集）》、168.00 和 100。初始化内容在 [init.sql](../hw12-docker/init.sql)。脚本不会删除原作业 6 的表，数据位于 Compose 自己的命名卷。

**第二步**，看看当前 Redis 键，再访问两次接口。

```bash
docker compose exec -T redis redis-cli PING
docker compose exec -T redis redis-cli GET inventory:views:4
curl -sS http://127.0.0.1:19001/api/inventory/4 && echo
curl -sS http://127.0.0.1:19001/api/inventory/4 && echo
docker compose exec -T redis redis-cli GET inventory:views:4
```

首次 GET 键可能没有输出。Redis 的 INCR 可从缺失键开始计数。注意两次 HTTP 响应的 `stock` 相同，`views` 相差 1。库存从 MySQL 实时读取，浏览次数由 Redis 原子递增。

**第三步**，调用一个不存在的书号。

```bash
curl -i -sS http://127.0.0.1:19001/api/inventory/999999 && echo
docker compose exec -T redis redis-cli EXISTS inventory:views:999999
```

预期 HTTP 404，且 Redis 返回 0。控制器会先检查 MySQL 的查询结果，找不到书就直接结束，不为不存在的库存建计数键。

## 3. 展示容器网络与两阶段构建

**在 Java 容器里查服务名。**

```bash
docker compose exec -T inventory getent hosts mysql redis
docker compose port inventory 9001
docker compose exec -T inventory sh -c 'echo "$SPRING_DATASOURCE_URL"; echo "$SPRING_DATA_REDIS_HOST:$SPRING_DATA_REDIS_PORT"'
```

第一个命令返回两行内网地址。IP 由 Docker 分配，重建时可以变化。最后一个命令应显示 `mysql:3306/bookstore_inventory` 和 `redis:6379`，不需要复制 IP 到代码里。只输出目标地址，避免把含密码的整个环境贴进截图。

**确认最终容器里有哪些文件和工具。**

```bash
docker compose exec -T inventory sh -c 'id && ls -lh /app && java -version'
docker compose exec -T inventory sh -c '
  for tool in java javac mvn; do
    command -v "$tool" || echo "$tool 未安装"
  done
  test ! -d /build && test ! -d /app/src && echo "没有构建目录和应用源码目录"
'
docker image history hw12-inventory
```

可以看到 `/app/app.jar`、JRE 17 和 UID 10001。`java` 可以运行应用，`javac` 和 `mvn` 不在运行镜像内。[第二张截图](../hw12-docker/evidence/02-api.png) 把运行身份、Java 版本和实际 API 响应放在了同一屏上。

## 4. 停止、重新启动和打包

```bash
docker compose down
docker compose up -d --wait
python3 scripts/verify.py
docker compose down
```

普通 `down` 删除本项目的容器和网络，保留 MySQL 和 Redis 命名卷。重启后计数延续。不要为普通重启加 `-v`，它会同时删除这些卷。

回到原工程根目录再打包。

```bash
cd /Users/zhuolifeng/work_dir/Web
python3 -B scripts/package_hw11_hw12.py 12
unzip -l hw12-submission.zip
unzip -t hw12-submission.zip
```

提交 `hw12-submission.zip`。压缩包有一份 [简要报告](../hw12-docker/HW12_DOCKER.md)、两张截图、验证输出、Dockerfile、构建上下文白名单、Compose、POM、初始化 SQL、验证脚本和需要的 Java 源码。无需提交整个 hw6-seata、Seata Server、target、下载的第三方依赖或镜像。

## 5. 常见报错

| 现象 | 处理方式 |
| --- | --- |
| Cannot connect to the Docker daemon | 启动 Docker Desktop，等 `docker version` 同时显示 Client 和 Server |
| COPY 提示找不到 inventory-service | 检查解压时是否丢失同级的 `hw6-seata`，以及 `build.context` 是否指向上一级 |
| 19001 被占用 | 在当前终端执行 `export HW12_PORT=19002` 后重新 up，访问网址也改成 19002。验证脚本读取同一变量 |
| mysql 一直 unhealthy | 查看 `docker compose logs --tail 60 mysql`，核对数据库、初始化 SQL 和业务账号，避免公开完整日志中的随机口令 |
| 修改密码后访问失败 | MySQL 已初始化的卷会保留旧账号。恢复首次建卷的 `HW12_DB_PASSWORD` 或用数据库管理方式更新口令 |
| 修改 init.sql 后数据没有变化 | 初始化脚本只在空数据目录运行。已有卷需要单独执行数据迁移 |
| `curl: (52) Empty reply from server`，且 inventory 显示 `health: starting` | Java 还没启动完，等几秒重试，或改用 `docker compose up -d --wait` |
| Java 容器运行但 curl 失败 | 对照 `docker compose ps` 的健康状态、主机映射端口和 `docker compose logs --tail 50 inventory` |
| 自动验证偶尔计数超出 2 | 暂停其他 4 号书详情请求，再运行脚本。其他书号的计数使用不同 Redis 键 |

---

# 第二部分　作业要求与 5 个评分点

## 2.1 Dockerfile 语法与镜像选择　1 分

打开 [Dockerfile](../hw12-docker/Dockerfile)。从两个 `FROM` 讲起。

| 阶段 | 基础镜像 | 它要完成的事 |
| --- | --- | --- |
| build | `maven:3.9-eclipse-temurin-17` | 提供 Maven 和 JDK，编译 Java 17 源码并打包 |
| 最终运行 | `eclipse-temurin:17-jre-jammy` | 提供运行 Spring Boot 所需的 Java 17 运行时及健康检查命令 |

工程基于 Spring Boot 3.2.5，编译目标为 Java 17。运行时选用本机 arm64 能拉取的 Jammy JRE 镜像。这个镜像中实际检查过存在 `curl`，所以容器健康探针可以请求 Actuator。

`WORKDIR /app` 确定运行目录。`USER 10001:10001` 使应用用普通身份运行。`ENTRYPOINT ["java", "-jar", "app.jar"]` 用数组形式直接执行 Java，进程能收到容器停止信号。`EXPOSE 9001` 标明应用监听端口，宿主机端口由 Compose 设置。

## 2.2 两阶段构建和体积优化　1 分

```dockerfile
FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY hw12-docker/pom.xml .
COPY hw6-seata/inventory-service/src/main/java/ src/main/java/
COPY hw12-docker/src/main/java/ src/main/java/
RUN --mount=type=cache,target=/root/.m2 mvn -B -ntp package

FROM eclipse-temurin:17-jre-jammy
WORKDIR /app
COPY --from=build /build/target/inventory.jar app.jar
USER 10001:10001
EXPOSE 9001
ENTRYPOINT ["java", "-jar", "app.jar"]
```

第一阶段的名字是 `build`。两个 COPY 将上次的库存中心和新增详情接口放到同一个 Maven 源码目录。原有 Java 文件包括启动类、控制器、服务、两个 DTO 和 XID 过滤器。新增的 [InventoryDetailController](../hw12-docker/src/main/java/com/bookstore/inventory/controller/InventoryDetailController.java) 位于同一个 Spring 扫描范围内。独立的 [pom.xml](../hw12-docker/pom.xml) 指定产物名为 `inventory.jar`，并引入 JDBC、MySQL、Redis 和 Actuator。

第二个 FROM 以 JRE 为基础重新开始。`COPY --from=build` 指定唯一需要跨阶段传递的应用产物。Maven 仓库保存在构建缓存中，编译器、原始源码和构建目录留在构建阶段。最终镜像包含可执行应用包及运行依赖。关于这条指令可查看 [Docker 的多阶段构建说明](https://docs.docker.com/build/building/multi-stage/)。

**为什么运行镜像仍有约 298 MB？** JRE 基础层也占空间。实测本机 JRE 镜像约 255 MB，应用包约 42 MB，还包括文件系统层等开销。镜像大小与压缩后上传的源码 ZIP 大小含义不同。这次没有构建单阶段对照镜像，因此无需声称节省了某个固定百分比。

**构建上下文为什么设为上一级？** Dockerfile 位于 `hw12-docker`，同时要读相邻的 `hw6-seata`。Compose 把父目录作为上下文，再由 [Dockerfile.dockerignore](../hw12-docker/Dockerfile.dockerignore) 只放行 POM 和两处 Java 源码。这样前端依赖、以往证据、数据库目录和作业压缩包都不需要进入构建上下文。

## 2.3 编排 MySQL、Redis 和已有微服务　1 分

从 [docker-compose.yml](../hw12-docker/docker-compose.yml) 的 `services` 节点往下看。每一项定义一种服务。

| 服务 | 使用的资源 | 数据与生命周期 |
| --- | --- | --- |
| mysql | `mysql:8.4`，业务库 `bookstore_inventory` | `mysql-data` 挂载到 `/var/lib/mysql`。空卷首次启动时读取只读的 `01-inventory.sql` |
| redis | `redis:7.2-alpine`，开启 AOF | `redis-data` 挂载到 `/data`，按书号记录浏览次数 |
| inventory | 根据 Dockerfile 本地构建 | Spring Boot 读取 Compose 环境变量，通过 JDBC 和 StringRedisTemplate 访问两种存储 |

**如何证明复用了作业 6？** 打开原来的 [InventoryApplication](../hw6-seata/inventory-service/src/main/java/com/bookstore/inventory/InventoryApplication.java)、[InventoryController](../hw6-seata/inventory-service/src/main/java/com/bookstore/inventory/controller/InventoryController.java) 和 [InventoryService](../hw6-seata/inventory-service/src/main/java/com/bookstore/inventory/service/InventoryService.java)。原 `GET /api/inventory` 和 `POST /api/inventory/deduct` 都随 Java 源码编译。可以从列表接口看到作业 6 的五本库存样本。为了让演示可重复，本次验证只查询库存。

原工程用 Seata 协调订单和库存两个数据库。这个部署目标只有一个库存服务。它保留原 Java 代码依赖的 Seata Core 类型，通过独立 POM 启动，本地事务由 Spring 管理。这里没有运行 Seata Server，也没有演示订单跨库回滚。作业 6 原有工程和启动配置保持原样。

**为什么增加一个详情接口？** 列表查询本来只读取 MySQL。为了在一次正常业务请求里同时检验 Redis，本次增加按书号查询详情并累计浏览次数的功能。控制器实际执行以下逻辑。

```java
var rows = jdbc.queryForList("SELECT title, price, stock FROM inventory WHERE book_id = ?", bookId);
if (rows.isEmpty()) {
    throw new ResponseStatusException(HttpStatus.NOT_FOUND, "书籍不存在");
}
long views = redis.opsForValue().increment("inventory:views:" + bookId);
```

示例省略取行和组装返回对象的语句。`?` 绑定书号。只有查询到书才进行 INCR。库存值实时读取，浏览数独立记录，用户刷新不会扣库存。

## 2.4 容器内部网络与启动依赖　1 分

### 服务名、容器端口和宿主机端口

Compose 默认给同一项目的服务创建网络。本例项目名为 `hw12`，默认网络通常叫 `hw12_default`。Docker 的服务名解析让库存容器可以访问 `mysql` 和 `redis`。可对照 [Compose 网络说明](https://docs.docker.com/compose/how-tos/networking/)。

| 请求方 | 目标 | 使用的地址 | 原因 |
| --- | --- | --- | --- |
| 宿主机浏览器 | Java API | `127.0.0.1:19001` | 通过端口映射访问 |
| inventory 容器 | MySQL | `mysql:3306` | 同一 Compose 网络内使用服务名 |
| inventory 容器 | Redis | `redis:6379` | 容器之间直接访问 Redis 的监听端口 |
| inventory 健康探针 | 自己的 Actuator | `localhost:9001` | 探针运行在 Java 容器内 |
| mysql 健康探针 | 自己的数据库 | `127.0.0.1:3306` | 探针运行在 MySQL 容器内 |

同样是 `localhost`，站在 Java 容器里指的是 Java 容器自身。站在宿主机上指的是宿主机。答辩时先说清楚请求从哪里发出，就能解释为什么连接字符串和健康探针写法不同。

### 启动顺序和健康检查

```yaml
depends_on:
  mysql:
    condition: service_healthy
  redis:
    condition: service_healthy
```

MySQL 进程启动后还要初始化数据目录、创建用户、执行 SQL。Redis 也有自己的启动阶段。这里让 Java 等两个依赖都健康，避免最早一批查询碰上还没建好的表。可参考 [Compose 启动顺序](https://docs.docker.com/compose/how-tos/startup-order/)。

1. MySQL 通过 TCP 使用业务账号访问指定库，运行 `SELECT 1 FROM inventory LIMIT 1`。这一步能检查账号、数据库和表是否可用。确认五条样本的内容还要看列表或详情接口。
2. Redis 执行 `redis-cli ping`，确认实例响应。
3. 两项通过后 Compose 启动 inventory。Java 自身通过 `curl -fsS http://localhost:9001/actuator/health` 检查健康，连接数据库和 Redis 的状态也参与健康判断。

`depends_on` 约束启动阶段。运行过程中如果 Redis 断开，已经运行的 Java 进程仍需处理连接异常，健康状态也可能变为 DOWN。

## 2.5 成功启动和提供 API 的证据　1 分

[第一张图](../hw12-docker/evidence/01-compose.png) 记录 `docker compose up -d`、三个容器都健康、端口映射、应用健康检查、HTTP 200 和完整业务响应。[第二张图](../hw12-docker/evidence/02-api.png) 补充运行用户、JRE 版本、真实 MySQL 数据、Redis 计数变化和服务名解析。

| 如果老师问 | 可以指向哪里 |
| --- | --- |
| 怎么知道 Java 真的启动了 | 容器状态和从宿主机收到的 HTTP 200 |
| 怎么知道 MySQL 里有这本书 | 验证脚本独立查表，并与两次 HTTP 响应的标题、单价、库存逐一比较 |
| 怎么知道 Redis 确实被调用 | 请求前后同一个键增加了 2，两个响应分别返回对应的新值 |
| 能否证明按服务名连接 | Compose 环境变量、容器中的 getent 输出和成功的业务请求一起说明 |
| 怎么确认没把 Maven 一起交上去 | 看第二个 FROM、跨阶段 COPY、验证脚本和 ZIP 文件清单 |

### 两分钟课堂演示

1. **前 25 秒**，打开 Dockerfile，指出 JDK 编译、JRE 运行和 `COPY --from=build`。
2. **接着 25 秒**，打开 Compose，读出两个服务名、两个健康条件和一处宿主机端口映射。
3. **接着 30 秒**，执行 `docker compose up -d --wait` 和 `docker compose ps`，确认三个服务都是 healthy。首次演示前可预先构建，避免课堂上等待网络下载。
4. **最后 40 秒**，执行 `curl -i` 读 4 号库存，再运行 `python3 scripts/verify.py`。指着两次响应和 Redis 差值解释为什么库存保持 100。

---

# 第三部分　延伸问答

## Q1　Dockerfile、镜像、容器和 Compose 各自负责什么？

Dockerfile 描述构建步骤。执行构建得到镜像。基于镜像可以启动容器，里面运行 Java 进程。Compose 描述多个容器怎样一起工作，例如用哪些镜像、挂载什么卷、依赖谁、哪些端口对外可达。

## Q2　为什么不在宿主机先运行 Maven，直接复制 target 下的文件？

作业要求把编译也放进 Dockerfile。构建容器固定 Maven 和 JDK 环境，解压后即使宿主机没有本项目的 target 目录，Docker 仍能从源码生成应用包。`--mount=type=cache` 可复用 Maven 下载的依赖，减少后续构建时间。

## Q3　为什么 EXPOSE 9001 之后还需要 ports？

EXPOSE 描述镜像提供的端口。真正负责宿主机端口转发的是 Compose 的 `ports`。本例限制在 `127.0.0.1`，便于本机演示。其他机器无法直接通过本机局域网地址访问该映射。

## Q4　为什么本机 MySQL、Redis 已经运行也不会抢端口？

各个容器有自己的网络空间。MySQL 和 Redis 只在项目内部监听，没有把它们绑定到宿主机的 3306、6379。只需留意本机给 Java 服务使用的 19001。

## Q5　用 GET 统计浏览数可以精确表示看过这本书的人数吗？

一次成功的详情查询就会增加计数。一个用户刷新三次会贡献三次，请求重试也可能多算。若要统计独立人数，需要确定用户身份和时间窗口，再按用户去重。

## Q6　Redis 的 INCR 为什么适合并发计数？

先 GET 再 SET 会有竞争窗口。两个请求都读到 13，再分别写 14，最终只增加 1。INCR 由 Redis 在一个命令内完成读取、递增和写回。两个请求依次得到 14 和 15。这个性质只覆盖 Redis 操作，MySQL 查询和 Redis 计数之间没有跨库事务。

## Q7　数据库或缓存中途不可用怎么办？

查看 `docker compose ps`、`docker compose logs inventory` 和健康接口。当前详情请求需要两项依赖，Redis 写计数失败时请求也会失败。生产环境可以讨论允许计数暂时丢失、异步写入或返回降级标识。若业务必须精确记账，还需要更严格的重试和幂等设计。

## Q8　为什么没有部署 Kafka 和整个订单系统？

题目允许选一个以前的核心 Java 微服务。本次选库存中心，详情读取只访问 MySQL 与 Redis。作业 5 的异步下单涉及 Kafka，作业 6 的跨库事务涉及 Seata，调用路径不同。演示范围是库存 API 的可独立部署性。

## Q9　实验环境的密码应该怎样管理？

本地 Compose 给出可直接运行的演示值，并支持首次初始化前设置 `HW12_DB_PASSWORD`。Java 使用业务用户，MySQL 根账号采用随机口令。线上要把凭据放到专门的密钥管理机制中，限制访问权限，避免把日志、配置展开结果或个人密码带进提交包。

## Q10　答辩时如何用一句话概括？

我用 Maven 和 JDK 17 在第一阶段编译已有的库存微服务，只把应用包带到 JRE 运行镜像。Compose 等 MySQL 和 Redis 就绪后启动 Java，宿主机一次详情请求就能同时验证数据库库存和 Redis 浏览计数。
