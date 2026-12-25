"""End-to-end test of the main path: deploy platform, publish agents, execute runs."""

import subprocess
from contextlib import ExitStack
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def compose(folder, *args, **options):
    """Run Docker Compose in a folder."""
    command = ["docker", "compose", "--progress", "quiet", *args]
    return subprocess.run(command, cwd=ROOT / folder, check=True, **options)


@pytest.fixture
def platform():
    """Deploy platform and wait until it is ready."""
    was_running = compose("platform", "ps", "--quiet", stdout=subprocess.PIPE).stdout
    with ExitStack() as stack:
        if not was_running:
            stack.callback(compose, "platform", "down")
        compose("platform", "up", "--detach", "--wait")
        stack.callback(compose, "agents/runtimes", "down")
        stack.callback(compose, "agents/definitions", "down")
        stack.callback(compose, "execution", "down")
        yield


def test_every_run_succeeds(platform):
    """Publish agents and execute runs."""
    compose("agents/runtimes", "up", "--abort-on-container-failure")
    compose("agents/definitions", "up", "--abort-on-container-failure")
    compose("execution", "up", "--force-recreate", "--abort-on-container-failure")
