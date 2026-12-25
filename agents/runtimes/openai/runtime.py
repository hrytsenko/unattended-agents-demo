from agents import (
    Agent, MaxTurnsExceeded, OpenAIProvider, RunConfig, RunContextWrapper, Runner, function_tool,
)
from agents.mcp import MCPServer, MCPServerStreamableHttp, create_static_tool_filter
from definition import Definition
from run import Result, Run, main


class WorkspaceTools:
    """The agent's file tools. The SDK has none of its own for local files."""

    def __init__(self, run: Run, definition: Definition):
        self.root = run.workspace.resolve()
        supported = {"files.read": [self.list_files, self.read_file]}
        if unsupported := set(definition.capabilities) - set(supported):
            raise ValueError(f"unsupported capabilities: {', '.join(sorted(unsupported))}")
        self.tools = [
            function_tool(method, failure_error_function=self.explain)
            for capability in dict.fromkeys(definition.capabilities)
            for method in supported[capability]
        ]

    def list_files(self) -> str:
        """List all files in the workspace."""
        files = (path for path in self.root.rglob("*") if path.is_file())
        return "\n".join(sorted(str(path.relative_to(self.root)) for path in files))

    def read_file(self, path: str) -> str:
        """Read a text file from the workspace."""
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError(f"{path} is outside the workspace")
        return target.read_text("utf-8")

    def explain(self, context: RunContextWrapper, error: Exception) -> str:
        """Tell the model what went wrong. The SDK's default message gives no reason."""
        return f"Error: {error}"


class GatewayTools(MCPServerStreamableHttp):
    """The agent's MCP tools. A failed call fails the run instead of going to the model."""

    def __init__(self, run: Run, definition: Definition):
        super().__init__(
            name="gateway",
            params={
                "url": f"{run.gateway_url}/mcp",
                "headers": {"Authorization": f"Bearer {run.gateway_key}"},
            },
            tool_filter=create_static_tool_filter(allowed_tool_names=definition.mcp_tools),
            failure_error_function=None,
        )
        self.names = definition.mcp_tools

    async def check(self) -> None:
        """Fail the run if a tool is missing. The SDK would carry on."""
        if missing := set(self.names) - {tool.name for tool in await self.list_tools()}:
            raise RuntimeError(f"MCP tools not available: {', '.join(sorted(missing))}")

    async def call_tool(self, tool_name: str, *args, **kwargs):
        result = await super().call_tool(tool_name, *args, **kwargs)
        if result.is_error:
            detail = " ".join(
                text for item in result.content if (text := getattr(item, "text", ""))
            )
            raise RuntimeError(f"{tool_name} failed: {detail or 'tool returned an error'}")
        return result


async def execute(run: Run, definition: Definition) -> Result:
    workspace_tools = WorkspaceTools(run, definition)
    if not definition.mcp_tools:
        return await run_agent(run, definition, workspace_tools, [])
    async with GatewayTools(run, definition) as gateway_tools:
        await gateway_tools.check()
        return await run_agent(run, definition, workspace_tools, [gateway_tools])


async def run_agent(
    run: Run, definition: Definition, workspace_tools: WorkspaceTools, mcp_servers: list[MCPServer]
) -> Result:
    agent = Agent(
        name="agent",
        model=run.model,
        instructions=definition.instructions,
        tools=workspace_tools.tools,
        mcp_servers=mcp_servers,
    )
    provider = OpenAIProvider(
        base_url=f"{run.gateway_url}/v1", api_key=run.gateway_key, use_responses=True
    )
    # Traces would go straight to OpenAI, bypassing the gateway.
    config = RunConfig(model_provider=provider, tracing_disabled=True)
    try:
        result = await Runner.run(
            agent, definition.task, max_turns=definition.max_turns, run_config=config
        )
    except MaxTurnsExceeded as error:
        usage = error.run_data.context_wrapper.usage
        return Result(None, usage.input_tokens, usage.output_tokens, str(error))
    usage = result.context_wrapper.usage
    output = "" if result.final_output is None else str(result.final_output)
    return Result(output, usage.input_tokens, usage.output_tokens)


if __name__ == "__main__":
    main("openai", execute)
