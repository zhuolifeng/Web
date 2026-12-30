"""只打包本次提交的源码、配置、实验报告和运行证据。"""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
JAVA = "backend/src/main/java/com/bookstore"


def package(number, paths):
    target = ROOT / f"hw{number}-submission.zip"
    files = [ROOT / path for path in paths]
    for file in files:
        if not file.is_file() or file.stat().st_size == 0:
            raise ValueError(f"缺少提交文件 {file}")
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, file.relative_to(ROOT))
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError(f"压缩包校验失败 {target}")
        print(f"{target.name}  {len(files)} files  {target.stat().st_size} bytes")


HW9 = [
    "hw9-mongodb/HW9_MONGODB.md",
    "hw9-mongodb/docker-compose.yml",
    "hw9-mongodb/scripts/run_all.sh",
    "hw9-mongodb/scripts/01_seed.js",
    "hw9-mongodb/scripts/02_aggregate.js",
    "hw9-mongodb/scripts/render_evidence.py",
    "hw9-mongodb/evidence/01_seed.txt",
    "hw9-mongodb/evidence/01_seed.png",
    "hw9-mongodb/evidence/02_aggregate.txt",
    "hw9-mongodb/evidence/02_aggregate.png",
    "hw9-mongodb/scripts/verify_api.py",
    "hw9-mongodb/evidence/api-check.txt",
    "hw9-mongodb/evidence/03_page_reviews.png",
    "hw9-mongodb/evidence/04_page_posted.png",
    "backend/pom.xml",
    "backend/src/main/resources/reviews.properties",
    f"{JAVA}/review/ReviewConfig.java",
    f"{JAVA}/review/Review.java",
    f"{JAVA}/review/ReviewRepository.java",
    f"{JAVA}/review/ReviewService.java",
    f"{JAVA}/review/ReviewController.java",
    "backend/src/test/java/com/bookstore/review/ReviewServiceTest.java",
    "frontend/src/services/bookService.js",
    "frontend/src/pages/BookDetailPage.js",
    "frontend/src/components/BookReviews.js",
    "frontend/src/components/BookReviews.css",
    "frontend/src/__tests__/BookReviews.test.js",
]
HW10 = [
    "hw10-neo4j/HW10_NEO4J.md",
    "hw10-neo4j/docker-compose.yml",
    "hw10-neo4j/scripts/run_all.sh",
    "hw10-neo4j/scripts/01_init.cypher",
    "hw10-neo4j/scripts/02_check.cypher",
    "hw10-neo4j/scripts/verify_api.py",
    "hw10-neo4j/evidence/graph-check.txt",
    "hw10-neo4j/evidence/api-check.txt",
    "hw10-neo4j/evidence/01-neo4j-browser.png",
    "hw10-neo4j/evidence/01b-three-body-paths.png",
    "hw10-neo4j/evidence/02-recommendations.png",
    "hw10-neo4j/evidence/03-detail.png",
    "backend/pom.xml",
    "backend/src/main/resources/recommendations.properties",
    f"{JAVA}/recommendation/GraphConfig.java",
    f"{JAVA}/recommendation/GraphUser.java",
    f"{JAVA}/recommendation/GraphBook.java",
    f"{JAVA}/recommendation/RecommendationRepository.java",
    f"{JAVA}/recommendation/RecommendationService.java",
    f"{JAVA}/recommendation/RecommendationController.java",
    f"{JAVA}/repository/BookRepository.java",
    "backend/src/test/java/com/bookstore/recommendation/RecommendationServiceTest.java",
    "frontend/src/App.js",
    "frontend/src/components/Layout.js",
    "frontend/src/services/bookService.js",
    "frontend/src/pages/RecommendationsPage.js",
    "frontend/src/pages/RecommendationsPage.css",
    "frontend/src/__tests__/RecommendationsPage.test.js",
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("number", nargs="?", type=int, choices=[9, 10])
    number = parser.parse_args().number
    if number in (None, 9):
        package(9, HW9)
    if number in (None, 10):
        package(10, HW10)
