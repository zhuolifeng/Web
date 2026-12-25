"""复用上次作业的非空检查、相对路径压缩和 CRC 校验。仅打包下列文件。"""
import argparse

from package_hw9_hw10 import JAVA, package

INVENTORY = "hw6-seata/inventory-service/src/main/java/com/bookstore/inventory"
HW11 = [
    "hw11-milvus/HW11_MILVUS.md",
    "hw11-milvus/docker-compose.yml",
    "hw11-milvus/embedEtcd.yaml",
    "hw11-milvus/milvus-user.yaml",
    "hw11-milvus/requirements.txt",
    "hw11-milvus/sample-books.json",
    "hw11-milvus/scripts/setup.sh",
    "hw11-milvus/scripts/run_all.sh",
    "hw11-milvus/scripts/embedding_server.py",
    "hw11-milvus/scripts/index_books.py",
    "hw11-milvus/scripts/verify_api.py",
    "hw11-milvus/evidence/index-books.txt",
    "hw11-milvus/evidence/reindex.txt",
    "hw11-milvus/evidence/api-check.txt",
    "hw11-milvus/evidence/01-attu-index.png",
    "hw11-milvus/evidence/01b-attu-data.png",
    "hw11-milvus/evidence/02-semantic.png",
    "hw11-milvus/evidence/03-detail.png",
    "hw11-milvus/evidence/04-filters.png",
    "backend/src/main/resources/application-hw11.properties",
    "backend/src/main/resources/hw11-books.sql",
    f"{JAVA}/config/SecurityConfig.java",
    f"{JAVA}/semantic/SemanticClient.java",
    f"{JAVA}/semantic/SemanticSearchService.java",
    f"{JAVA}/semantic/SemanticSearchController.java",
    "backend/src/test/java/com/bookstore/semantic/SemanticSearchServiceTest.java",
    "frontend/src/App.js",
    "frontend/src/components/Layout.js",
    "frontend/src/pages/HomePage.js",
    "frontend/src/services/bookService.js",
    "frontend/src/pages/SemanticSearchPage.js",
    "frontend/src/pages/SemanticSearchPage.css",
    "frontend/src/__tests__/SemanticSearchPage.test.js",
    "frontend/public/images/hw11-data.svg",
    "frontend/public/images/hw11-network.svg",
    "frontend/public/images/hw11-algorithms.svg",
    "frontend/public/images/hw11-earth.svg",
]
HW12 = [
    "hw12-docker/HW12_DOCKER.md",
    "hw12-docker/Dockerfile",
    "hw12-docker/Dockerfile.dockerignore",
    "hw12-docker/docker-compose.yml",
    "hw12-docker/init.sql",
    "hw12-docker/pom.xml",
    "hw12-docker/src/main/java/com/bookstore/inventory/controller/InventoryDetailController.java",
    "hw12-docker/scripts/verify.py",
    "hw12-docker/evidence/01-compose.png",
    "hw12-docker/evidence/02-api.png",
    "hw12-docker/evidence/verify.txt",
    f"{INVENTORY}/InventoryApplication.java",
    f"{INVENTORY}/config/SeataXidFilter.java",
    f"{INVENTORY}/controller/InventoryController.java",
    f"{INVENTORY}/dto/DeductRequest.java",
    f"{INVENTORY}/dto/DeductResult.java",
    f"{INVENTORY}/service/InventoryService.java",
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("number", nargs="?", type=int, choices=[11, 12])
    number = parser.parse_args().number
    if number in (None, 11):
        package(11, HW11)
    if number in (None, 12):
        package(12, HW12)
