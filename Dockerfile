# Build the official Telegram Local Bot API server.
FROM ubuntu:24.04 AS bot-api-build
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git cmake g++ make gperf libssl-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git clone --depth 1 --recurse-submodules https://github.com/tdlib/telegram-bot-api.git
WORKDIR /src/telegram-bot-api/build
RUN cmake -DCMAKE_BUILD_TYPE=Release .. \
    && cmake --build . --target install -j2

# Python bot runtime.
FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates curl libssl3 zlib1g \
    && rm -rf /var/lib/apt/lists/*
COPY --from=bot-api-build /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]
