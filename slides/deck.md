---
marp: true
theme: demo
lang: en
title: Unattended agents
description: "A demo factory for unattended agents: a platform, agents, and their runs."
paginate: true
---

# Unattended agents

An **unattended agent** runs in a pipeline or in production without direct human oversight. Running such agents requires a **software factory**, and this demo presents a bare-minimum one.

From the agent's perspective, the factory focuses on controls that serve as guardrails for unattended execution. The primary controls are:

- **Published versions.** Agents are published to a registry, and each run declares its versions.
- **Isolated networks.** Agents have no internet access and reach only platform services.
- **Controlled access.** Agents use models and MCP servers only through a gateway.
- **Observable behavior.** Each run is recorded as a trace, with its model and tool calls.

---

# Factory

A minimal factory needs an **orchestrator** that runs agents and a **platform** that provides them with shared services. The platform includes a registry for agents, a gateway to models and MCP servers, and telemetry to trace agent runs.

![w:1136 Factory: an orchestrator runs an agent. The agent pulls from the registry, calls the gateway, and sends traces to telemetry, which together form the platform. The gateway calls the providers of models and MCP servers.](diagrams/factory.svg)

---

# Agent

An agent consists of a **definition**, which says what to do, and a **runtime**, which decides how to do it. The same definition can run on different runtimes, and the same runtime can run different definitions.

The agent works in a **workspace**, which can be mounted or ephemeral. The **run** declares all of these, along with other settings, such as the model.

![w:1136 Agent: an orchestrator starts a run, which declares an agent. The agent consists of a runtime and a definition, uses the platform, and handles a workspace.](diagrams/agent.svg)

---

# Published versions

The two parts of an agent are published to the **registry** separately: a runtime as an OCI image, and a definition as an OCI artifact. Each has its own version tag, so it can change without the other.

The **run** declares which version of each part to use. The orchestrator pulls the runtime to start the agent, which then pulls its definition. Updating an agent, or rolling it back, only means changing a version in the manifest.

![w:727 Published versions: an orchestrator starts a run and runs an agent. The run declares version tags, which identify a runtime image and a definition artifact in the registry. The orchestrator pulls the runtime, and the agent pulls the definition.](diagrams/registry.svg)

---

# Isolated networks

Agents run in an **isolated network** without internet access. Its **network policy** lets them reach only the registry, the gateway, and telemetry.

The gateway is the only way out to models and MCP servers. This doesn't depend on how the agent behaves: even a misled agent has no other route.

![w:901 Isolated networks: an agent runs in the agent network, which enforces a network policy. From there, it reaches only the platform networks, with the registry, the gateway, and telemetry. Only the gateway calls the providers.](diagrams/network.svg)

---

# Controlled access

Agents use models and MCP servers only through the **gateway**. It declares them as virtual models and virtual servers, so agents don't need to know which real ones are behind them.

An agent has only a **virtual key**, and the gateway decides which models that key can use. The provider keys stay in the gateway, so an agent can't leak them.

![w:845 Controlled access: an agent uses a virtual key to call the gateway, which declares virtual models and virtual servers. The gateway uses provider keys to call the real models and MCP servers behind them.](diagrams/gateway.svg)

---

# Observable behavior

Nobody watches an unattended agent while it works, so a **trace** has to explain the run afterwards. It shows the model and tool calls, their order, and how long they took.

The agent and the gateway send spans to **telemetry**, which composes one trace from them. By default, prompts and replies are left out, because they can be sensitive.

![w:727 Observable behavior: a run declares an agent, which calls the gateway. The agent and the gateway send spans to telemetry, which consists of a collector and a trace store. Telemetry composes a trace, which explains the run.](diagrams/telemetry.svg)

---

# From slides to code

The demo factory has three parts:

- **Platform.** Zot stores published agents, agentgateway controls access, Jaeger stores traces, and aimock emulates models and MCP servers.
- **Agents.** Runtimes are written with the Claude Agent SDK and the OpenAI Agents SDK, and published with BuildKit. Definitions are written as code, in YAML and Markdown, and published with ORAS.
- **Runs.** Manifests are written as code, in YAML, and executed with Docker Compose, which also deploys the platform.

Proceed to the code on [GitHub](https://github.com/hrytsenko/unattended-agents-demo).
