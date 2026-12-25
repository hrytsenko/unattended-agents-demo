"""An agent definition: what the agent does. ORAS pulls it from the registry."""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFINITION_DIR = Path("/agent/definition")
ARTIFACT_TYPE = "application/vnd.example.agent-definition.v1"  # set by definitions/compose.yaml


@dataclass(frozen=True)
class Definition:
    name: str
    digest: str
    instructions: str
    task: str
    capabilities: list[str]
    mcp_tools: list[str]  # as the gateway names them: <server>_<tool>
    max_turns: int


def load_definition(reference: str) -> Definition:
    """Pull a definition, unpack it and read it."""
    found = json.loads(oras("manifest", "fetch", "--format", "json", reference))
    if found["content"].get("artifactType") != ARTIFACT_TYPE:
        raise ValueError(f"{reference} is not an agent definition")
    # Clear any files left over if a container is restarted without --force-recreate.
    DEFINITION_DIR.mkdir(parents=True, exist_ok=True)
    for entry in DEFINITION_DIR.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    # This reference is pinned by digest, so a tag that moves now makes no difference.
    oras("pull", "--output", str(DEFINITION_DIR), found["reference"])
    print(f"loaded {reference} ({found['digest']})")

    document = yaml.safe_load((DEFINITION_DIR / "agent.yaml").read_text("utf-8"))
    spec = document["spec"]
    return Definition(
        name=document["metadata"]["name"],
        digest=found["digest"],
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


def oras(*args: str) -> str:
    # ORAS expects HTTPS unless told otherwise.
    plain_http = ["--plain-http"] if os.environ.get("AGENT_REGISTRY_PLAIN_HTTP") == "1" else []
    done = subprocess.run(["oras", *args, *plain_http], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError(
            done.stderr.strip() or done.stdout.strip() or f"oras exited with {done.returncode}"
        )
    return done.stdout
