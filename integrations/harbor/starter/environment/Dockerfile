FROM python:3.12-slim
WORKDIR /app
COPY finding.schema.json .
RUN chown 10001:10001 /app
USER 10001:10001
