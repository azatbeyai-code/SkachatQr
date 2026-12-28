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

# Build the cookies-free YouTube PO Token script with its required Node.js 22 runtime.
FROM node:22-bookworm-slim AS pot-provider-build
RUN apt-get update && apt-get install -y --no-install-recommends \
    git ca-certificates python3 make g++ pkg-config \
    libcairo2-dev libpango1.0-dev libjpeg-dev libgif-dev librsvg2-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN git clone --depth 1 --branch 2.0.2 \
    https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git
WORKDIR /src/bgutil-ytdlp-pot-provider/server
RUN npm ci && npx tsc

# Python bot runtime.
FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates curl libssl3 libstdc++6 zlib1g \
    libcairo2 libpango-1.0-0 libjpeg62-turbo libgif7 librsvg2-2 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=bot-api-build /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
COPY --from=pot-provider-build /usr/local/bin/node /usr/local/bin/node
# Install Agent Reach as an isolated CLI tool; /search remains optional if upstream install is unavailable.
ENV PATH="/root/.local/bin:${PATH}"
RUN if bash -o pipefail -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'; then \
    uv tool install --python python3.13 https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip \
      || echo "WARNING: Agent Reach install failed; SkachatQr will start with /search unavailable."; \
    else echo "WARNING: uv install failed; SkachatQr will start with /search unavailable."; fi

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=pot-provider-build /src/bgutil-ytdlp-pot-provider /app/bgutil-ytdlp-pot-provider
RUN chmod +x /app/start.sh
CMD ["/app/start.sh"]
