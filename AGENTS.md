# Agent guide

For what the project is and how to run it, see [README.md](README.md).

## Vision

This project is a working demo of a bare-minimum factory for unattended agents. For simplicity, it uses Docker as the orchestrator, but Kubernetes is always kept in mind as the preferred choice for production. The demo covers the key features of such a factory: versioned artifacts, isolated networks, controlled access, and observable behavior.

## Composition

The demo has three parts:

- **Platform** combines shared services, such as the registry and the gateway, and defines the isolated networks that the other parts join. It includes mocks of models and MCP servers, so realistic agents can run without external dependencies.
- **Agents** combine runtimes for Claude and OpenAI with bare-minimum definitions for a few tasks.
- **Runs** combine manifests of agent runs with a sample workspace. For simplicity, all runs share the same read-only workspace.

## Tests

The project relies on a minimal set of end-to-end tests, which deploy the platform, publish the agents, and run them. The pipeline uses these tests to verify the factory.

## Slides

The slides present the demo before a drill-down into the code. They should explain the vision and introduce all the necessary concepts, with diagrams to visualize them.

The diagrams follow conventions defined in the shared styles. Components are rectangles with solid borders: blue if they are part of the factory, gray if they are external. Artifacts, such as definitions, keys, and traces, are rectangles with dashed borders and follow the same color convention.

When you update a diagram specification, always render its SVG with the `Slides: Render diagrams` task from `.vscode/tasks.json`. Each specification must have an SVG and vice versa, so remove any orphaned SVGs.
