# Image of the Python side: the generator and the Spark job (pyspark runs Spark in local mode inside it).
FROM python:3.13-slim-trixie

RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps \
 && rm -rf /var/lib/apt/lists/*
# java is on PATH (amd64 or arm64): pyspark finds it without JAVA_HOME
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY coldchain ./coldchain
COPY sql ./sql

# Spark fetches the Kafka connector and the PostgreSQL JDBC driver at its first start into /root/.ivy2.5.2
# (a volume in docker-compose.yml, so only once)
CMD ["python", "-m", "coldchain.pipeline"]
