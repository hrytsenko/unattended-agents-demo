FROM python:3.12-slim

# Enable ORAS for definitions.
COPY --from=ghcr.io/oras-project/oras:v1.5.0 /bin/oras /usr/local/bin/oras

# Set up agent runtime.
COPY claude/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && useradd --uid 1000 --create-home agent \
    && install -d -o agent -g agent /agent/definition /agent/workspace /agent/reports
COPY common claude/runtime.py /app/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# Enable OTel for traces.
ENV OTEL_SERVICE_NAME=claude-runtime \
    OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf \
    OTEL_TRACES_EXPORTER=otlp OTEL_METRICS_EXPORTER=none OTEL_LOGS_EXPORTER=none
# Turn on the SDK's own spans.
ENV CLAUDE_CODE_ENABLE_TELEMETRY=1 \
    CLAUDE_CODE_ENHANCED_TELEMETRY_BETA=1 \
    CLAUDE_CODE_PROPAGATE_TRACEPARENT=1
# Keep prompts, replies and tool data out of the spans.
ENV OTEL_LOG_USER_PROMPTS=0 OTEL_LOG_TOOL_DETAILS=0 OTEL_LOG_TOOL_CONTENT=0

USER agent
WORKDIR /agent/workspace
ENTRYPOINT ["opentelemetry-instrument", "python", "/app/runtime.py"]
