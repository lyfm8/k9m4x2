FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN adduser --disabled-password --gecos "" --uid 10001 optibot

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py ./
COPY src/ ./src/

RUN mkdir -p /app/data/articles /app/state /app/logs \
    && chown -R optibot:optibot /app

USER optibot

ENTRYPOINT ["python"]
CMD ["main.py"]
