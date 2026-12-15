FROM eclipse-temurin:25-jdk
WORKDIR /app
COPY . .
RUN chmod +x mvnw \
    && mkdir -p ./calculadora/db \
    && ./mvnw flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf --batch-mode --errors \
    && ./mvnw clean package -DskipTests --batch-mode
EXPOSE 8080
CMD ["java", "-Dspring.profiles.active=offline", "-jar", "target/api-regime-geral.jar"]
