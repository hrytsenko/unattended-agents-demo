FROM python:3.12-slim

COPY --from=ghcr.io/oras-project/oras:v1.5.0 /bin/oras /usr/local/bin/oras

COPY claude/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && useradd --uid 1000 --create-home agent \
    && install -d -o agent -g agent /agent/definition /agent/workspace /agent/results
COPY common claude/runtime.py /app/

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER agent
WORKDIR /agent/workspace
ENTRYPOINT ["python", "/app/runtime.py"]
