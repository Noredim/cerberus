FROM eclipse-temurin:25-jdk
WORKDIR /app
COPY . .
RUN apt-get update && apt-get install -y --no-install-recommends maven && rm -rf /var/lib/apt/lists/* \
    && mkdir -p ./calculadora/db \
    && mvn flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf --batch-mode --errors \
    && mvn clean package -DskipTests --batch-mode
EXPOSE 8080
CMD ["java", "-Dspring.profiles.active=offline", "-jar", "target/api-regime-geral.jar"]
