# Unattended agent demo

A demo factory for unattended agents: a platform, agents, and their runs.
It shows a realistic way to build one:

- Agents are split into a runtime and a definition.
- Agents are versioned and stored in a registry.
- Agents run in an isolated network, without internet access.
- Agents reach models and MCP tools through an AI gateway.
- Agent runs are recorded as traces.

The split matters most: the definition says what to do, and the runtime decides how to do it.
The same definition can run on different runtimes, and the same runtime can run different definitions.

## Usage

You only need Docker.
The demo comes with fake model providers and a fake MCP server, so no real API keys are needed.

In the project folder:

```shell
cp platform/.env.example platform/.env
cp runs/.env.example runs/.env

# start the platform
docker compose -f platform/compose.yaml up --detach --wait

# publish the agent runtimes
docker compose -f agents/runtimes/compose.yaml up
docker compose -f agents/runtimes/compose.yaml down

# publish the agent definitions
docker compose -f agents/definitions/compose.yaml up
docker compose -f agents/definitions/compose.yaml down

# run the agents
docker compose -f runs/compose.yaml up --force-recreate
```

The last command runs two sample definitions on both runtimes, four runs in total.
All of them work on the same email, `runs/workspace/email.eml`:

- `proofread` points out mistakes and rude wording. It uses no MCP tools.
- `triage` decides if the email is urgent. If it is, it sends a notification with an MCP tool.

When you're done, clean up the runs and stop the platform:

```shell
docker compose -f runs/compose.yaml down
docker compose -f platform/compose.yaml down
```

In VS Code, the same `docker compose` steps are available under **Terminal > Run Task**, with names that start with `Factory:`.

## Layout

- `platform/`: the shared services: registry, gateway, telemetry, fake model providers and fake MCP server.
- `agents/runtimes/`: agent runtimes, based on the Claude Agent SDK and the OpenAI Agents SDK.
- `agents/definitions/`: agent definitions, each with a task, instructions, capabilities and MCP tools.
- `runs/manifests/`: manifests of agent runs, which combine runtimes and definitions.
- `runs/workspace/`: the files the agents work on.
- `tests/`: an end-to-end test.
- `slides/`: a slide deck for the demo.

## Runs

An agent run combines a runtime, a definition and a model.
Each run has a manifest in `runs/manifests/`, named `<runtime>-<definition>.yaml`.
The manifest specifies all three.

Docker Compose can't read the runtime image from the manifest, so `runs/compose.yaml` names it too.
On Kubernetes, an operator would need only the manifest.

The manifest doesn't name the files to work on.
Instead, `runs/compose.yaml` mounts `runs/workspace/` into each container at `/agent/workspace/`, read-only.
On Kubernetes, the manifest would also refer to a workspace, and either the operator or the runtime would set it up.

When a container starts, the runtime in it:

1. Pulls the definition named in the manifest with [ORAS](https://oras.land) and unpacks it.
2. Configures its SDK with the definition's task, instructions, tools and turn limit.
3. Runs the agent, and stops it if it reaches the run's time limit.

Each runtime stores its reports in its own Docker volume, `factory-runs_claude-data` or `factory-runs_openai-data`.
A report shows how the run ended, the agent's reply, the tokens it used and the reference of its definition, pinned by digest.
Each start adds a folder to the volume:

```text
claude-triage/                       the run's name
  20261224T160326Z-3f2a9c1b7d4e/     the start time in UTC, and the container's ID
    run.yaml                         a copy of the manifest
    report.json                      the report
```

If a run fails, its report has the error instead of the reply and the tokens.
If a run can't load its definition, nothing is stored and the error is only in the log.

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
That is why the address in `runs/compose.yaml` differs from the one in a run's manifest.

## Models

Runtimes reach models and MCP tools through the gateway, [agentgateway](https://agentgateway.dev).
While the platform is running, you can browse it at <http://localhost:16010/ui>.
The fake model providers in this demo, one for Anthropic and one for OpenAI, are [aimock](https://github.com/CopilotKit/aimock).

A run names a virtual model, `fast` or `smart`, so it doesn't depend on a provider:

```yaml
spec:
  model: smart
```

The gateway maps it to a provider model and sets the reasoning effort.
The provider model depends on the runtime, which the gateway recognizes by its key.
For example, for the Claude runtime, the gateway maps `fast` to `claude-haiku-5-5` with low effort.
Runs can't use provider models directly.

To use real models, change these settings in `platform/.env` and add your API keys there:

```shell
ANTHROPIC_BASE_URL=https://api.anthropic.com/v1
OPENAI_BASE_URL=https://api.openai.com/v1
```

This costs money and sends the workspace files that agents read to the providers.

## Tools

Agents can use two kinds of tools: built-in tools, which the runtime provides, and MCP tools, which agents reach through the platform.
The fake MCP server is also [aimock](https://github.com/CopilotKit/aimock).

A definition lists the capabilities it needs, such as `read`:

```yaml
spec:
  capabilities: [read]
```

Each runtime provides them with its built-in tools.
On Claude, these are the SDK's `Read` and `Glob`. On OpenAI, they are the runtime's own functions, `list_files` and `read_file`.

A definition also names the MCP servers and tools it needs, if any:

```yaml
spec:
  mcpServers:
    - name: notifications
      tools: [send_notification]
```

Runtimes reach all MCP servers through the `/mcp` endpoint of the [gateway](#models).
There, a tool is named `<server>_<tool>`, such as `notifications_send_notification`.
The gateway's configuration, `platform/gateway/config.yaml`, says where each server is.
A run fails if an MCP tool is missing, but if a call to one fails, the model gets the error and decides what to do.

## Traces

Each run is recorded as one [OpenTelemetry](https://opentelemetry.io) trace: the run itself, its model and tool calls, and the gateway requests behind them.
The runtimes and the gateway send their parts of it to an [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/), which forwards them to [Jaeger](https://www.jaegertracing.io).
Runs can reach only the collector, so they can't read the traces of other runs.

While the platform is running, you can browse the traces at <http://localhost:17010>, under the services `claude-runtime` and `openai-runtime`.
They are kept in memory, so stopping the platform deletes them.

The runtimes add only one span of their own, for the whole run. The rest come from the SDKs and the gateway.

Spans don't include prompts, replies or tool data, because these can be sensitive.
The exception is OpenAI's error message for a failed tool call, which can include some tool data.
To include all of this content, change these variables in the runtimes' Dockerfiles and publish the runtimes again:

- On Claude, set `OTEL_LOG_USER_PROMPTS`, `OTEL_LOG_TOOL_DETAILS` and `OTEL_LOG_TOOL_CONTENT` to `1`.
- On OpenAI, set `OPENINFERENCE_HIDE_INPUTS`, `OPENINFERENCE_HIDE_OUTPUTS` and `OPENINFERENCE_HIDE_LLM_INVOCATION_PARAMETERS` to `false`.

## Tests

One end-to-end test does the steps from [Usage](#usage) and checks that each run succeeded.
It needs [uv](https://docs.astral.sh/uv/) and both `.env` files:

```shell
cd tests
uv run pytest       # add -s to see what Compose does
```

If the platform is set up to use real models, the test makes real model calls, which cost money.

## Slides

The slide deck is published at [GitHub Pages](https://hrytsenko.github.io/unattended-agents-demo/).
Its source, `slides/deck.md`, is written in [Marp](https://marp.app), and a workflow publishes each change on `main` to GitHub Pages.
Each diagram in it is a [D2](https://d2lang.com) specification with the SVG rendered from it.

After you change a specification, render the SVG and commit both.
In VS Code, use **Terminal > Run Task > Slides: Render diagrams**.
