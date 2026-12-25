"""One run of an agent, from run.yaml to result.json.

Each runtime.py calls `main` with its name and an async `execute(run, definition)`.
"""

import asyncio
import json
import os
import shutil
import socket
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml
from definition import Definition, load_definition

AGENT_DIR = Path("/agent")
RUN_FILE = AGENT_DIR / "run" / "run.yaml"


@dataclass(frozen=True)
class Run:
    name: str
    definition: str  # its reference in the registry
    model: str
    timeout_seconds: int
    workspace: Path
    gateway_url: str
    gateway_key: str


@dataclass(frozen=True)
class Result:
    output: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def load_run() -> Run:
    document = yaml.safe_load(RUN_FILE.read_text("utf-8"))
    spec = document["spec"]
    return Run(
        name=document["metadata"]["name"],
        definition=spec["definition"],
        model=spec["model"],
        timeout_seconds=spec["timeoutSeconds"],
        workspace=AGENT_DIR / "workspace",
        gateway_url=os.environ["AGENT_GATEWAY_URL"].rstrip("/"),
        gateway_key=os.environ["AGENT_GATEWAY_KEY"],
    )


def main(runtime: str, execute: Callable[[Run, Definition], Awaitable[Result]]) -> None:
    run = load_run()
    definition = load_definition(run.definition)
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{socket.gethostname()}"
    results_dir = AGENT_DIR / "results" / definition.name / run_id
    results_dir.mkdir(parents=True)
    shutil.copy(RUN_FILE, results_dir)

    try:
        result = asyncio.run(asyncio.wait_for(execute(run, definition), run.timeout_seconds))
    except TimeoutError:
        result = Result(error=f"stopped after {run.timeout_seconds} seconds")
    except Exception as error:  # a run that has started must always report a result
        result = Result(error=f"{type(error).__name__}: {error}")

    failed = result.error is not None
    status = "failed" if failed else "succeeded"
    report = {
        "run": run.name,
        "runtime": runtime,
        "definition": {"digest": definition.digest},
        "status": status,
        "output": result.output,
        "error": result.error,
        "usage": {"inputTokens": result.input_tokens, "outputTokens": result.output_tokens},
    }
    (results_dir / "result.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(f"{runtime}: {definition.name}/{run_id} {status}")
    print(result.error if failed else result.output)
    print(f"tokens: {result.input_tokens} in, {result.output_tokens} out")
    sys.exit(1 if failed else 0)
