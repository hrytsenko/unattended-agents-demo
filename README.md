# Unattended agents

A demo factory for unattended agents: a platform, agents, and their runs.
It illustrates the following principles:

- Agents are split into a runtime and a definition.
- Agents are versioned and stored in a registry.
- Agents run in an isolated network, without internet access.
- Agents reach models and MCP tools through a gateway.
- Agent runs are recorded as traces.

The split matters most: the definition says what to do, and the runtime decides how to do it.
The same definition can run on different runtimes, and the same runtime can run different definitions.

## Usage

You only need Docker.
The demo comes with mock providers, so no real API keys are needed.

In the project folder:

```shell
cp platform/.env.example platform/.env
cp runs/.env.example runs/.env

# start platform
docker compose -f platform/compose.yaml up --detach --wait

# publish agent runtimes
docker compose -f agents/runtimes/compose.yaml up

# publish agent definitions
docker compose -f agents/definitions/compose.yaml up

# execute agent runs
docker compose -f runs/compose.yaml up --force-recreate
```

The last command runs two sample definitions, `proofread` and `triage`, on both runtimes.

When you're done, remove the containers and stop the platform:

```shell
docker compose -f runs/compose.yaml down
docker compose -f agents/definitions/compose.yaml down
docker compose -f agents/runtimes/compose.yaml down
docker compose -f platform/compose.yaml down
```

In VS Code, the same `docker compose` steps are available under **Terminal > Run Task**, with names that start with `Factory:`.

## Layout

- `platform/`: the shared services: registry, gateway, telemetry, and mock providers.
- `agents/runtimes/`: agent runtimes, based on the Claude Agent SDK and the OpenAI Agents SDK.
- `agents/definitions/`: agent definitions, each with a task, instructions, tools and a turn limit.
- `runs/manifests/`: manifests of agent runs, which combine runtimes and definitions.
- `runs/workspace/`: the sample files that all agents work on.
- `tests/`: an end-to-end test.
- `slides/`: a slide deck.

## Runs

An agent run combines a runtime, a definition and a model.
Each run has a manifest, named `<runtime>-<definition>.yaml`, that specifies all three.

On Docker, `runs/compose.yaml` names the runtime image too, because Docker Compose can't read it from the manifest.
On Kubernetes, an operator would need only the manifest.

The manifest doesn't name the files to work on.
On Docker, Docker Compose mounts the sample workspace into each container.
On Kubernetes, the manifest would also refer to a workspace, and either the operator or the runtime would set it up.

When a container starts, the runtime in it:

1. Pulls the definition named in the manifest and unpacks it.
2. Configures its SDK with the definition's task, instructions, tools and turn limit.
3. Runs the agent until it finishes, fails, or reaches the time or turn limit.

Each runtime stores its reports in its own Docker volume.
A report shows how the run ended, including the final output and the tokens used.
Each run adds a folder to the volume:

```text
claude-triage/                       the run's name
  20261224T160326Z-3f2a9c1b7d4e/     the run's start time and its container's ID
    run.yaml                         the run manifest
    report.json                      the run report
```

If a run fails, its report has the error instead of the final output and the tokens used.
If a run can't load its definition, nothing is stored and the error is only in the log.

## Agents

Runs use only what is published to the registry, [Zot](https://zotregistry.dev).
While the platform is running, the registry console is available at <http://localhost:15000>.

Runtimes and definitions are published the same way.
In both cases, Docker Compose starts containers that mount the folders and push the results to the registry.
The containers don't need access to Docker, so the same steps would also work in CI or on Kubernetes.

What the containers push differs:

- **A runtime is an OCI image.** [BuildKit](https://github.com/moby/buildkit) builds it from the Dockerfile and pushes it as `registry:5000/demo/agent-runtime/<name>:dev`.
- **A definition is an OCI artifact.** [ORAS](https://oras.land) pushes the folder's files as one artifact, `registry:5000/demo/agent-definition/<name>:dev`.

Containers reach the registry at `registry:5000`, over a Docker network.
Docker itself isn't on that network, so it pulls runtime images from the same registry at `localhost:15000`.
That is why the address of a runtime image in `runs/compose.yaml` differs from the one in the run's manifest.

## Models

Runtimes reach models and MCP servers through the gateway, [agentgateway](https://agentgateway.dev).
While the platform is running, the gateway console is available at <http://localhost:16010/ui>.
By default, the gateway uses mock providers for Anthropic and OpenAI, both based on [aimock](https://github.com/CopilotKit/aimock).

Runs can't use provider models directly.
Instead, a run names a virtual model, `fast` or `smart`, so it doesn't depend on a provider:

```yaml
spec:
  model: smart
```

The gateway maps it to a provider model and sets the reasoning effort.
The provider model depends on the runtime, which the gateway recognizes by its key.
For example, for the Claude runtime, the gateway maps `fast` to `claude-haiku-5-5` with low effort.

To use real models, change the providers' base URLs and add your API keys in `platform/.env`:

```shell
ANTHROPIC_BASE_URL=https://api.anthropic.com/v1
OPENAI_BASE_URL=https://api.openai.com/v1
```

## Tools

Agents can use two kinds of tools: built-in tools, which the runtime provides, and MCP tools, which MCP servers provide.
The platform provides a mock MCP server, also based on [aimock](https://github.com/CopilotKit/aimock).

A definition lists the virtual capabilities it needs, such as `read`:

```yaml
spec:
  capabilities: [read]
```

Each runtime maps them to its own built-in tools.
For example, on Claude, `read` stands for the SDK's `Read` and `Glob`.
On OpenAI, it stands for the runtime's own functions, `list_files` and `read_file`.

A definition also names the MCP servers and tools it needs, if any:

```yaml
spec:
  mcpServers:
    - name: notifications
      tools: [send_notification]
```

Runtimes reach all MCP servers through a single virtual MCP server, which the gateway provides.
The gateway's configuration says which servers are behind it and where they are.
On the virtual server, a tool is named `<server>_<tool>`, such as `notifications_send_notification`.
The gateway exposes only the tools allowed in `platform/gateway/config.yaml`, so a new tool has to be added there too.
A run fails if an MCP tool is missing, but if a call to one fails, the model gets the error and decides what to do.

## Traces

Each run is recorded as one [OpenTelemetry](https://opentelemetry.io) trace.
It includes the run itself, its model and tool calls, and the gateway requests behind them.
The runtimes add only one span of their own, for the whole run.
The rest come from the SDKs and the gateway.

The runtimes and the gateway send their parts of the trace to an [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/), which forwards them to [Jaeger](https://www.jaegertracing.io).
Runs can reach only the collector, so they can't read the traces of other runs.

While the platform is running, the tracing console is available at <http://localhost:17010>.
Look for the services `claude-runtime` and `openai-runtime`.
Traces are kept in memory, so stopping the platform deletes them.

By default, spans don't include prompts, replies or tool data, because these can be sensitive.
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

## Slides

The slide deck is published at [GitHub Pages](https://hrytsenko.github.io/unattended-agents-demo/).
It is written in [Marp](https://marp.app), with diagrams rendered from [D2](https://d2lang.com) specifications.

After you change a specification, render its SVG and commit both.
In VS Code, use **Terminal > Run Task > Slides: Render diagrams**.
