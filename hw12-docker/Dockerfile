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
