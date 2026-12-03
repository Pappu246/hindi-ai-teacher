FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt build-requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade -r build-requirements.txt \
    && python -m pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY prompts ./prompts
RUN groupadd -r app && useradd -r -g app -d /app -s /sbin/nologin app \
    && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
