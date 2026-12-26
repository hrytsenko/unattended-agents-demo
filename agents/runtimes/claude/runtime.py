from contextlib import aclosing

from claude_agent_sdk import (
    ClaudeAgentOptions, Message, ResultError, ResultMessage, SystemMessage, query,
)
from run import Definition, Result, Run, main


class BuiltInTools:
    """Tools for the agent's capabilities. They come with the SDK."""

    def __init__(self, definition: Definition):
        supported = {"files.read": ["Read", "Glob"]}
        if unsupported := set(definition.capabilities) - set(supported):
            raise ValueError(f"unsupported capabilities: {', '.join(sorted(unsupported))}")
        self.names = [
            name
            for capability in dict.fromkeys(definition.capabilities)
            for name in supported[capability]
        ]


class MCPTools:
    """The agent's MCP tools."""

    def __init__(self, run: Run, definition: Definition):
        self.names = [f"mcp__gateway__{tool}" for tool in definition.mcp_tools]
        self.servers = {
            "gateway": {
                "type": "http",
                "url": f"{run.gateway_url}/mcp",
                "headers": {"Authorization": f"Bearer {run.gateway_key}"},
            }
        } if self.names else {}

    def check(self, message: Message) -> None:
        """Fail the run if a tool is missing. The SDK would carry on."""
        if isinstance(message, SystemMessage) and message.subtype == "init":
            if missing := set(self.names) - set(message.data["tools"]):
                raise RuntimeError(f"MCP tools not available: {', '.join(sorted(missing))}")


async def execute(run: Run, definition: Definition) -> Result:
    built_in_tools = BuiltInTools(definition)
    mcp_tools = MCPTools(run, definition)
    options = ClaudeAgentOptions(
        model=run.model,
        system_prompt=definition.instructions,
        max_turns=definition.max_turns,
        cwd=run.workspace,
        tools=built_in_tools.names,
        # Exclude built-in tools from allowed to confine them to the workspace.
        allowed_tools=mcp_tools.names,
        mcp_servers=mcp_tools.servers,
        strict_mcp_config=True,
        # Ignore any instructions or settings from the workspace.
        setting_sources=[],
        env={
            "ANTHROPIC_BASE_URL": run.gateway_url,
            "ANTHROPIC_AUTH_TOKEN": run.gateway_key,
            # Skip telemetry, which would bypass the gateway.
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_MAX_RETRIES": "2",
        },
    )
    result = None
    try:
        async with aclosing(query(prompt=definition.task, options=options)) as messages:
            async for message in messages:
                mcp_tools.check(message)
                if isinstance(message, ResultMessage):
                    result = message
    except ResultError:
        # Raised after the result message, which says more.
        if result is None:
            raise
    if result is None:
        raise RuntimeError("the SDK returned no result")

    usage = result.usage or {}
    input_tokens = sum(
        usage.get(key) or 0
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    output_tokens = usage.get("output_tokens") or 0
    if result.is_error or result.subtype != "success":
        error = result.result or "; ".join(result.errors or []) or result.subtype
        return Result(None, input_tokens, output_tokens, error)
    return Result(result.result or "", input_tokens, output_tokens)


if __name__ == "__main__":
    main("claude", execute)
