FROM python:3.11-slim
WORKDIR /app
COPY . .
CMD ["python", "-B", "split_cli.py", "--catalog", "cases/catalog.ndjson"]
