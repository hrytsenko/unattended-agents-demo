# Unattended agent demo

A demo factory for unattended agents: a platform, the agents, and their execution.
It shows a realistic way to build one:

- Agents are versioned and stored in a registry.
- Agents reach models and MCP tools through an AI gateway.
- Each agent is split into a runtime and a definition.

The split matters most: the definition says what to do, and the runtime decides how to do it.
The same definition can run on different runtimes, and the same runtime can run different definitions.

## Try it

You only need Docker.
The demo comes with a fake model provider and a fake MCP server, so no API keys are needed.

In the project folder:

```shell
cp platform/.env.example platform/.env
cp execution/.env.example execution/.env

# start the platform
docker compose -f platform/compose.yaml up --detach --wait

# publish the agent runtimes
docker compose -f agents/runtimes/compose.yaml up
docker compose -f agents/runtimes/compose.yaml down

# publish the agent definitions
docker compose -f agents/definitions/compose.yaml up
docker compose -f agents/definitions/compose.yaml down

# run the agents
docker compose -f execution/compose.yaml up --force-recreate
```

The last command runs two sample definitions on both runtimes, so four runs in total.
All of them work on the same email, `execution/workspace/email.eml`:

- `proofread` points out mistakes and rude wording. It uses no MCP tools.
- `triage` decides if the email is urgent, and if so, sends a notification with an MCP tool.

When you're done, clean up the runs and stop the platform:

```shell
docker compose -f execution/compose.yaml down
docker compose -f platform/compose.yaml down
```

In VS Code, the same `docker compose` steps are available under **Terminal > Run Task**, with names that start with `Factory:`.

## Project layout

- `platform/`: the shared services: registry, gateway, fake model provider and fake MCP server.
- `agents/runtimes/`: agent runtimes, based on the Claude Agent SDK and the OpenAI Agents SDK.
- `agents/definitions/`: agent definitions, each with a task, instructions, capabilities and MCP tools.
- `execution/runs/`: agent runs, which combine runtimes and definitions.
- `execution/workspace/`: the files the agents work on.
- `tests/`: an end-to-end test.

## Runs

An agent run combines a runtime, a definition and a model.
Each run has a folder in `execution/runs/`, named `<runtime>-<definition>`.
The manifest in it, `run.yaml`, names all three and sets a time limit.

Docker Compose can't read the runtime image from the manifest, so `execution/compose.yaml` names it too.
If you change one, change the other.
On Kubernetes, an operator would need only the manifest.

The manifest doesn't name the files to work on.
Instead, `execution/compose.yaml` mounts `execution/workspace/` into each container at `/agent/workspace`, read-only, and passes in the gateway key.
On Kubernetes, the manifest would also refer to a workspace, and either the operator or the runtime would set it up.

When a container starts, the runtime in it:

1. Pulls the definition named in `run.yaml` and unpacks it. It uses [ORAS](https://oras.land), which also suits production setups.
2. Configures its SDK with the definition's task, instructions and tools.
3. Runs the agent, and stops it if it reaches the time limit.

The log shows how each run ended, the agent's reply, the tokens it used and the digest of its definition.
The same details are kept in a Docker volume for each runtime, `factory-runs_claude-data` and `factory-runs_openai-data`.
Each start adds a folder to it:

```text
triage/                              the definition's name
  20261224T160326Z-3f2a9c1b7d4e/     the start time in UTC, and the container's ID
    run.yaml                         a copy of the manifest
    result.json                      the result
```

If a run can't load its definition, nothing is stored and the error is only in the log.
Results stay until you delete them with `docker compose -f execution/compose.yaml down --volumes`.

## Agents

Runs use only what is published to the registry, [Zot](https://zotregistry.dev).
While the platform is running, you can browse it at <http://localhost:15000>.

Runtimes and definitions are published the same way: `docker compose up` starts containers that mount the folders and push them to the registry.
What the containers push differs:

- **A runtime is a container image.** [BuildKit](https://github.com/moby/buildkit) builds it from the Dockerfile and pushes it as `registry:5000/demo/agent-runtime/<name>:dev`.
- **A definition is a set of files.** ORAS pushes the folder's files as one artifact, `registry:5000/demo/agent-definition/<name>:dev`.

Neither needs access to Docker, so both would also work in a CI job or a Kubernetes cluster.

Containers reach the registry at `registry:5000`, over a Docker network.
Docker itself isn't on that network, so it pulls runtime images from the same registry at `localhost:15000`.
That is why the address in `execution/compose.yaml` differs from the one in a run's manifest.

## Models and tools

Runtimes reach models and MCP tools through the gateway, [agentgateway](https://agentgateway.dev).
While the platform is running, you can browse it at <http://localhost:16001/ui>.
The fake model provider and the fake MCP server behind it are both [aimock](https://github.com/CopilotKit/aimock).

A run names the model, so the same definition can run with different models:

```yaml
spec:
  model: gpt-5.6-luna
```

The gateway allows only `claude-*` models for the Claude runtime and `gpt-*` models for the OpenAI runtime.

A definition names the MCP servers and tools it needs, if any:

```yaml
spec:
  mcpServers:
    - name: notifications
      tools: [send_notification]
```

The gateway's configuration, `platform/gateway/config.yaml`, says where each server is.
The run fails if a tool is missing or a call to it fails.

To use real models, change these settings in `platform/.env`, add your API keys there, and start the platform again:

```shell
ANTHROPIC_BASE_URL=https://api.anthropic.com/v1
OPENAI_BASE_URL=https://api.openai.com/v1
```

This costs money and sends the workspace files that agents read to the providers.

## Tests

One end-to-end test does the steps from [Try it](#try-it) and checks that each run succeeded, including any MCP calls.
It needs [uv](https://docs.astral.sh/uv/) and both `.env` files:

```shell
cd tests
uv run pytest       # add -s to see what Compose does
```

The test publishes your current source to the local registry.
It stops the platform at the end, unless it was already running.
With real models, it needs both API keys and makes real model calls.
