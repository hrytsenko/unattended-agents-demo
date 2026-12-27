---
marp: true
theme: demo
lang: en
title: Unattended agents
description: "A demo factory for unattended agents: a platform, agents, and their execution."
paginate: true
---

# Unattended agents

A demo factory for unattended agents. It rests on two pillars:

- Agents are versioned, and each run is declared in a manifest.
- Agents access any internal or external system through shared services.

---

# Factory

A minimal factory needs an orchestrator that runs agents and a platform that provides them with shared services. The platform includes a registry for agents, a gateway to models and MCP tools, and telemetry to trace agent runs.

![w:1136 Factory: an orchestrator runs an agent. The agent pulls from the registry, calls the gateway, and sends traces to telemetry, which together form the platform. The gateway calls the providers of models and MCP tools.](diagrams/factory.svg)

---

# Agent

An agent consists of a **definition**, which says what to do, and a **runtime**, which decides how to do it. The same definition can run on different runtimes, and the same runtime can run different definitions.

The agent works in a **workspace**, which can be mounted or ephemeral. The **run** declares all of these, along with other settings, such as the model.

![w:1136 Agent: an orchestrator starts a run, which declares an agent. The agent consists of a runtime and a definition, uses the platform, and handles a workspace.](diagrams/agent.svg)
