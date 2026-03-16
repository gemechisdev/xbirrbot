# StarterBot – Minimal Python runtime
FROM python:3.11-slim

RUN useradd -m -u 10014 -s /bin/bash appuser

RUN apt-get update && \
    apt-get install -y --no-install-recommends git && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

COPY --chown=appuser:appuser . /app/
WORKDIR /app/

RUN python3 -m pip install --upgrade pip setuptools && \
    pip3 install --no-cache-dir --requirement requirements.txt

USER appuser

CMD ["python3", "main.py"]
