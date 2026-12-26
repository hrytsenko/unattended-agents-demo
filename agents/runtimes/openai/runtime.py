from agents import (
    Agent, MaxTurnsExceeded, OpenAIProvider, RunConfig, RunContextWrapper, Runner, function_tool,
)
from agents.mcp import MCPServerStreamableHttp, create_static_tool_filter
from run import Definition, Result, Run, main


def explain(context: RunContextWrapper, error: Exception) -> str:
    """Tell the model why a tool call failed. The SDK's default message gives no reason."""
    return f"Error: {error}"


class BuiltInTools:
    """Tools for the agent's capabilities. The SDK has none for local files, so this adds them."""

    def __init__(self, run: Run, definition: Definition):
        self.root = run.workspace.resolve()
        supported = {"files.read": [self.list_files, self.read_file]}
        if unsupported := set(definition.capabilities) - set(supported):
            raise ValueError(f"unsupported capabilities: {', '.join(sorted(unsupported))}")
        self.tools = [
            function_tool(method, failure_error_function=explain)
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


class MCPTools(MCPServerStreamableHttp):
    """The agent's MCP tools."""

    def __init__(self, run: Run, definition: Definition):
        super().__init__(
            name="gateway",
            params={
                "url": f"{run.gateway_url}/mcp",
                "headers": {"Authorization": f"Bearer {run.gateway_key}"},
            },
            tool_filter=create_static_tool_filter(allowed_tool_names=definition.mcp_tools),
            failure_error_function=explain,
        )
        self.names = definition.mcp_tools

    async def check(self) -> None:
        """Fail the run if a tool is missing. The SDK would carry on."""
        if missing := set(self.names) - {tool.name for tool in await self.list_tools()}:
            raise RuntimeError(f"MCP tools not available: {', '.join(sorted(missing))}")

    async def call_tool(self, *args, **kwargs):
        """Raise the errors a tool returns. The SDK would pass them on like normal results."""
        result = await super().call_tool(*args, **kwargs)
        if result.is_error:
            raise RuntimeError(" ".join(getattr(item, "text", "") for item in result.content))
        return result


async def execute(run: Run, definition: Definition) -> Result:
    built_in_tools = BuiltInTools(run, definition)
    mcp_tools = MCPTools(run, definition)
    provider = OpenAIProvider(
        base_url=f"{run.gateway_url}/v1", api_key=run.gateway_key, use_responses=True
    )
    # Skip telemetry, which would bypass the gateway.
    config = RunConfig(model_provider=provider, tracing_disabled=True)
    agent = Agent(
        name="agent",
        model=run.model,
        instructions=definition.instructions,
        tools=built_in_tools.tools,
        mcp_servers=[mcp_tools] if definition.mcp_tools else [],
    )
    try:
        if definition.mcp_tools:
            await mcp_tools.connect()
            await mcp_tools.check()
        result = await Runner.run(
            agent, definition.task, max_turns=definition.max_turns, run_config=config
        )
    except MaxTurnsExceeded as error:
        usage = error.run_data.context_wrapper.usage
        return Result(None, usage.input_tokens, usage.output_tokens, str(error))
    finally:
        await mcp_tools.cleanup()
    usage = result.context_wrapper.usage
    output = "" if result.final_output is None else str(result.final_output)
    return Result(output, usage.input_tokens, usage.output_tokens)


if __name__ == "__main__":
    main("openai", execute)
