from contextlib import aclosing

from claude_agent_sdk import (
    AssistantMessage, ClaudeAgentOptions, Message, ResultError, ResultMessage, SystemMessage,
    ToolResultBlock, ToolUseBlock, UserMessage, query,
)
from definition import Definition
from run import Result, Run, main


class WorkspaceTools:
    """The agent's file tools. They are built into the SDK."""

    def __init__(self, definition: Definition):
        supported = {"files.read": ["Read", "Glob"]}
        if unsupported := set(definition.capabilities) - set(supported):
            raise ValueError(f"unsupported capabilities: {', '.join(sorted(unsupported))}")
        self.names = [
            name
            for capability in dict.fromkeys(definition.capabilities)
            for name in supported[capability]
        ]


class GatewayTools:
    """The agent's MCP tools. The SDK calls them itself, so this follows its messages."""

    def __init__(self, run: Run, definition: Definition):
        self.names = [f"mcp__gateway__{tool}" for tool in definition.mcp_tools]
        self.calls = {}
        self.servers = {
            "gateway": {
                "type": "http",
                "url": f"{run.gateway_url}/mcp",
                "headers": {"Authorization": f"Bearer {run.gateway_key}"},
            }
        } if self.names else {}

    def check(self, message: Message) -> None:
        """Fail the run if a tool is missing or a call to one fails. The SDK would carry on."""
        if isinstance(message, SystemMessage) and message.subtype == "init":
            if missing := set(self.names) - set(message.data["tools"]):
                raise RuntimeError(f"MCP tools not available: {', '.join(sorted(missing))}")
        elif isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock) and block.name in self.names:
                    self.calls[block.id] = block.name
        elif isinstance(message, UserMessage) and isinstance(message.content, list):
            for block in message.content:
                if isinstance(block, ToolResultBlock) and block.is_error:
                    if name := self.calls.get(block.tool_use_id):
                        raise RuntimeError(f"{name} failed: {block.content}")


async def execute(run: Run, definition: Definition) -> Result:
    workspace_tools = WorkspaceTools(definition)
    gateway_tools = GatewayTools(run, definition)
    options = ClaudeAgentOptions(
        model=run.model,
        system_prompt=definition.instructions,
        max_turns=definition.max_turns,
        cwd=run.workspace,
        tools=workspace_tools.names,
        # File tools work inside cwd. Anything outside it needs an approval that nobody can give
        # here, so it is denied. Don't add file tools to allowed_tools: it would approve every path.
        # Unlisted gateway MCP tools remain visible in the schema, so allowed_tools denies calls to
        # them at invocation time rather than hiding them client-side.
        allowed_tools=gateway_tools.names,
        mcp_servers=gateway_tools.servers,
        # Ignore CLAUDE.md, settings and MCP servers found in the workspace.
        setting_sources=[],
        strict_mcp_config=True,
        env={
            "ANTHROPIC_BASE_URL": run.gateway_url,
            "ANTHROPIC_AUTH_TOKEN": run.gateway_key,
            # Keep Claude Code's internal Haiku calls on the run's allowed model.
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": run.model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_MAX_RETRIES": "2",
        },
    )
    result = None
    try:
        async with aclosing(query(prompt=definition.task, options=options)) as messages:
            async for message in messages:
                gateway_tools.check(message)
                if isinstance(message, ResultMessage):
                    result = message
    except ResultError:
        # Raised after the result message has arrived. That message says more, so use it.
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
