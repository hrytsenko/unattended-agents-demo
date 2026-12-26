FROM python:3.12-slim

# Enable ORAS for definitions.
COPY --from=ghcr.io/oras-project/oras:v1.5.0 /bin/oras /usr/local/bin/oras

# Set up agent runtime.
COPY openai/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && useradd --uid 1000 --create-home agent \
    && install -d -o agent -g agent /agent/definition /agent/workspace /agent/results
COPY common openai/runtime.py /app/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# Enable OTel for traces.
ENV OTEL_SERVICE_NAME=openai-runtime \
    OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf \
    OTEL_TRACES_EXPORTER=otlp OTEL_METRICS_EXPORTER=none OTEL_LOGS_EXPORTER=none
# Keep prompts, replies and tool data out of the spans.
ENV OPENINFERENCE_HIDE_INPUTS=true OPENINFERENCE_HIDE_OUTPUTS=true \
    OPENINFERENCE_HIDE_LLM_INVOCATION_PARAMETERS=true

USER agent
WORKDIR /agent/workspace
ENTRYPOINT ["opentelemetry-instrument", "python", "/app/runtime.py"]
