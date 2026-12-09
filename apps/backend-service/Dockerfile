# Frontend build
FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY apps/frontend/package.json apps/frontend/package-lock.json ./
RUN npm ci
COPY apps/frontend/vite.config.js ./
COPY apps/frontend/src ./src
RUN npm run build

# Build Stage
FROM eclipse-temurin:17-jdk-alpine AS build
WORKDIR /app/backend-service
COPY apps/backend-service/mvnw apps/backend-service/pom.xml ./
COPY apps/backend-service/.mvn .mvn
RUN tr -d '\r' < mvnw > mvnw_unix && mv mvnw_unix mvnw && chmod +x mvnw
RUN ./mvnw dependency:go-offline -B || true
COPY apps/backend-service/src src
COPY --from=frontend /app/frontend/dist /app/frontend/dist
RUN ./mvnw clean package -DskipTests

# Runtime Stage
FROM eclipse-temurin:17-jre-alpine
WORKDIR /app
COPY --from=build /app/backend-service/target/*.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]
