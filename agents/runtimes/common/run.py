"""What the runtimes share: loads a run and its definition, and stores the report."""

import asyncio
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml
from opentelemetry import trace

AGENT_DIR = Path("/agent")
RUN_FILE = AGENT_DIR / "run" / "run.yaml"
DEFINITION_DIR = AGENT_DIR / "definition"
ARTIFACT_TYPE = "application/vnd.example.agent-definition.v1"  # set by definitions/compose.yaml


@dataclass(frozen=True)
class Run:
    """An agent run, from its manifest and the environment."""

    id: str  # start time and container ID
    name: str
    definition: str  # tagged reference
    model: str
    timeout: int  # in seconds
    workspace_dir: Path
    report_dir: Path
    gateway_url: str
    gateway_key: str


@dataclass(frozen=True)
class Definition:
    """An agent definition, as pulled from the registry."""

    name: str
    reference: str  # pinned by digest
    instructions: str
    task: str
    capabilities: list[str]
    mcp_tools: list[str]  # as the gateway names them: <server>_<tool>
    max_turns: int


@dataclass(frozen=True)
class Result:
    """The result of an agent run."""

    output: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def load_run() -> Run:
    """Load the run manifest."""
    document = yaml.safe_load(RUN_FILE.read_text("utf-8"))
    spec = document["spec"]
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{socket.gethostname()}"
    name = document["metadata"]["name"]
    return Run(
        id=run_id,
        name=name,
        definition=spec["definition"],
        model=spec["model"],
        timeout=parse_duration(spec["timeout"]),
        workspace_dir=AGENT_DIR / "workspace",
        report_dir=AGENT_DIR / "reports" / name / run_id,
        gateway_url=os.environ["AGENT_GATEWAY_URL"].rstrip("/"),
        gateway_key=os.environ["AGENT_GATEWAY_KEY"],
    )


def parse_duration(duration: str) -> int:
    """Convert a duration, such as 5m, to seconds."""
    match = re.fullmatch(r"([0-9]+)([smh])", str(duration))
    if not match:
        raise ValueError(f"invalid duration: {duration}, expected a number with s, m or h")
    return int(match[1]) * {"s": 1, "m": 60, "h": 3600}[match[2]]


def load_definition(reference: str) -> Definition:
    """Pull a definition, unpack it and read it."""
    manifest = json.loads(run_oras("manifest", "fetch", "--format", "json", reference))
    if manifest["content"].get("artifactType") != ARTIFACT_TYPE:
        raise ValueError(f"{reference} is not an agent definition")

    pinned_reference = manifest["reference"]
    run_oras("pull", "--output", str(DEFINITION_DIR), pinned_reference)
    print(f"loaded {pinned_reference}")

    document = yaml.safe_load((DEFINITION_DIR / "agent.yaml").read_text("utf-8"))
    spec = document["spec"]
    return Definition(
        name=document["metadata"]["name"],
        reference=pinned_reference,
        instructions=(DEFINITION_DIR / "instructions.md").read_text("utf-8"),
        task=spec["task"],
        capabilities=spec.get("capabilities") or [],
        mcp_tools=[
            f"{server['name']}_{tool}"
            for server in spec.get("mcpServers") or []
            for tool in server["tools"]
        ],
        max_turns=spec["maxTurns"],
    )


def run_oras(*args: str) -> str:
    """Run an ORAS command and return its output."""
    plain_http = ["--plain-http"] if os.environ.get("AGENT_REGISTRY_PLAIN_HTTP") == "1" else []
    done = subprocess.run(["oras", *args, *plain_http], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError(
            done.stderr.strip() or done.stdout.strip() or f"oras exited with {done.returncode}"
        )
    return done.stdout


def main(runtime: str, execute: Callable[[Run, Definition], Awaitable[Result]]) -> None:
    """Execute the run and store its report. Each runtime passes its own `execute`."""
    run = load_run()
    definition = load_definition(run.definition)
    run.report_dir.mkdir(parents=True)
    shutil.copy(RUN_FILE, run.report_dir)

    attributes = {"agent.definition": definition.reference, "agent.run.id": run.id}
    with trace.get_tracer("runtime").start_as_current_span(run.name, attributes=attributes) as span:
        try:
            result = asyncio.run(asyncio.wait_for(execute(run, definition), run.timeout))
        except TimeoutError:
            result = Result(error=f"stopped after {run.timeout} seconds")
        except Exception as error:  # a run that has started must always report a result
            result = Result(error=f"{type(error).__name__}: {error}")
        failed = result.error is not None
        if failed:
            span.set_status(trace.StatusCode.ERROR)  # the report says why

    status = "failed" if failed else "succeeded"
    report = {
        "run": run.name,
        "runtime": runtime,
        "definition": definition.reference,
        "status": status,
        "output": result.output,
        "error": result.error,
        "usage": {"inputTokens": result.input_tokens, "outputTokens": result.output_tokens},
    }
    (run.report_dir / "report.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(f"{run.name}/{run.id} {status}")
    print(result.error if failed else result.output)
    print(f"tokens: {result.input_tokens} in, {result.output_tokens} out")
    sys.exit(1 if failed else 0)
