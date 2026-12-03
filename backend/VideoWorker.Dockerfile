FROM node:22-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV CHROME_BIN=/usr/bin/chromium
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv ffmpeg chromium fonts-noto-core fonts-dejavu-core \
    ca-certificates && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt build-requirements.txt ./
RUN python3 -m pip install --no-cache-dir --upgrade -r build-requirements.txt \
    && python3 -m pip install --no-cache-dir -r requirements.txt

COPY video_renderer ./video_renderer
RUN cd video_renderer && npm ci --omit=dev

COPY app ./app
COPY prompts ./prompts
RUN groupadd -r app && useradd -r -g app -d /app -s /sbin/nologin app \
    && mkdir -p /app/video_renderer/public \
    && chown -R app:app /app /opt/venv \
    && chmod -R u+rwX /app
USER app
CMD ["celery", "-A", "app.tasks.celery_app:celery_app", "worker", "--loglevel=INFO", "--concurrency=1"]
