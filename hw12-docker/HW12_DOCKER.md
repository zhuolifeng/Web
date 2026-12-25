# 作业 12　用 Docker Compose 部署书城库存中心

用一条命令启动 MySQL、Redis 和作业 6 的 Java 库存中心。宿主机请求 `GET /api/inventory/4`，服务从 MySQL 读取《三体（全集）》的价格与库存，在 Redis 累加访问次数，再把三项结果一起返回。

## 复现步骤

解压后保留同级目录 `hw6-seata/` 和 `hw12-docker/`。只需 Docker、Compose 和可用的网络。首次构建会下载镜像与 Maven 依赖，无需在本机另装 JDK 或数据库。

```bash
cd hw12-docker
docker compose up -d
docker compose ps
```

等三个服务都显示 `healthy` 再访问。需要命令直接等到就绪时，可以用 `docker compose up -d --wait`。默认只向本机开放 19001，若端口冲突可在启动前设置 `export HW12_PORT=19002`，并相应修改访问端口。

```bash
curl -i http://127.0.0.1:19001/actuator/health
curl -i http://127.0.0.1:19001/api/inventory/4
python3 scripts/verify.py
docker compose down
```

Python 3 仅用于自动核对。脚本连续读两次详情，要求此时没有其他人并发查询 4 号书。停止时保留数据卷，重启后浏览计数可以继续累加。

## 构建与网络

- [Dockerfile](Dockerfile) 第一阶段用 Maven 与 Temurin JDK 17 编译 [原库存中心源码](../hw6-seata/inventory-service/src/main/java/com/bookstore/inventory/) 和 [新增详情接口](src/main/java/com/bookstore/inventory/controller/InventoryDetailController.java)。[构建清单](pom.xml) 保留原代码使用的 Seata Core API，在单服务演示中采用本地事务。这个部署无需订单中心、Seata Server 或 Kafka。
- 第二阶段采用 Temurin 17 JRE Jammy，从第一阶段仅复制 `inventory.jar`，由 UID 10001 启动。本机 arm64 实测运行镜像约 298 MB，应用 JAR 约 42 MB。构建上下文由 [Dockerfile.dockerignore](Dockerfile.dockerignore) 限定。
- [Compose](docker-compose.yml) 将三个服务接入同一默认网络。库存服务通过 `mysql:3306/bookstore_inventory`、`redis:6379` 访问依赖。MySQL 首次在空卷执行 [init.sql](init.sql)，健康检查实际查询库存表。Redis 使用 PING。两项都通过后再启动 Java，使用 Actuator 检查服务健康。
- 价格与库存采用作业 6 的五条库存样本。MySQL 使用独立业务账号，首次建卷前可用 `HW12_DB_PASSWORD` 替换本地演示口令。Redis 开启 AOF。两者都未发布宿主机端口。

## 实测证据

[启动截图](evidence/01-compose.png) 中三个服务均为 healthy。宿主机收到 HTTP 200，返回 4 号书、单价 168 元、库存 100 和浏览次数 13。

![一键启动、容器状态与宿主机请求](evidence/01-compose.png)

[验证脚本](scripts/verify.py) 再读两次，访问数依次为 14 和 15，同一 Redis 键从 13 增至 15。两次库存均与 MySQL 相同。查询不存在的书号返回 404。脚本同时检查服务名解析、运行用户和构建工具是否留在镜像中。详见[原始输出](evidence/verify.txt)。

![JRE、接口结果与两个依赖的实测数据](evidence/02-api.png)
