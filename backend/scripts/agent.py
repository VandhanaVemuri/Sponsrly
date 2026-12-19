"""A job search agent: Claude plans the steps and uses the Sponsrly MCP server's tools to do them.

    python -m scripts.agent "Find 5 data analyst internships I can do on CPT" --resume resume.pdf
    python -m scripts.agent --resume resume.pdf                      # just chat
    python -m scripts.agent "Does Stripe sponsor?" --server https://sponsrly-api.onrender.com/mcp

Needs a Claude API key (ANTHROPIC_API_KEY in backend/.env) or a sign-in with `ant auth login`. Each question
costs a little; the total is shown at the end. To use the tools without a key, connect the MCP server to the
Claude app or Claude Code instead (see README).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any, Callable

import anthropic
import httpx2
from anthropic.lib.tools.mcp import async_mcp_tool
from mcp import Client, MCPError, StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.core.parsers import parse_resume  # noqa: E402

MODEL = "claude-opus-5-5"
DOLLARS = {"input": 4, "cache_write": 5, "cache_read": 0.2, "output": 20}  # per million tokens
MAX_STEPS = 15  # times Claude may use tools for one question

SYSTEM = """You help an international student in the US find jobs, using the Sponsrly tools.

Work out what the question needs, use the tools to find it, and check before you recommend: read the full post of a \
job you suggest, look at what it says about visas, and check the company's sponsorship record. If a search finds \
little, try other words or fewer filters, and say that you did.

Answer in short, plain sentences. For each job give the title, company, place, why it fits, anything to watch out \
for, and the apply link. Only state what the tools returned; if something is unknown, say so. You can't apply or \
send anything for the student."""


class WithResume:
    """Passes tool calls on to the MCP server, adding the student's resume where a tool takes one.

    Claude then never has to type the whole resume into a tool call, which would be slow, cost more and
    could change its words.
    """

    def __init__(self, client: Any, resume: str | None):
        self.client = client
        self.resume = resume
        self.takes_resume: set[str] = set()

    def adapt(self, tool: Any) -> Any:
        """The tool as Claude sees it."""
        schema = tool.input_schema
        if "resume_text" not in schema.get("properties", {}):
            return tool
        if self.resume:
            self.takes_resume.add(tool.name)
        note = "The student's resume is added for you." if self.resume else "There is no resume, so don't ask for a match."
        return tool.model_copy(update={
            "description": f"{tool.description}\n\n{note}",
            "input_schema": {
                **schema,
                "properties": {k: v for k, v in schema["properties"].items() if k != "resume_text"},
                "required": [k for k in schema.get("required", []) if k != "resume_text"],
            },
        })

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name in self.takes_resume:
            arguments = {**arguments, "resume_text": self.resume}
        return await self.client.call_tool(name, arguments)


async def agent_tools(client: Any, resume: str | None) -> list:
    through = WithResume(client, resume)
    tools = (await client.list_tools()).tools
    if not resume:
        tools = [t for t in tools if "resume_text" not in t.input_schema.get("required", [])]
    return [async_mcp_tool(through.adapt(t), through) for t in tools]


def dollars(usage: Any) -> float:
    return (usage.input_tokens * DOLLARS["input"] + (usage.cache_creation_input_tokens or 0) * DOLLARS["cache_write"]
            + (usage.cache_read_input_tokens or 0) * DOLLARS["cache_read"] + usage.output_tokens * DOLLARS["output"]) / 1e6


async def run(question: str, resume: str | None, client: Any, claude: anthropic.AsyncAnthropic,
              ask: Callable[[], str | None] | None = None, show: Callable[[str], None] = print) -> float:
    """Answer the question, then any more that `ask` returns. Gives back about what it cost in dollars."""
    first = f"<resume>\n{resume}\n</resume>\n\n{question}" if resume else question
    chat = claude.beta.messages.thread(  # remembers the conversation and sends only what is new
        model=MODEL,
        max_tokens=16_000,
        system=f"{SYSTEM}\n\n{client.instructions or ''}".strip(),
        tools=await agent_tools(client, resume),
        messages=[{"role": "user", "content": first}],
        cache_control={"type": "ephemeral"},  # each step re-reads the earlier ones
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if Claude declines, another Claude model answers instead
        unsupported_request_behavior="continue_unthreaded",
    )
    cost = 0.0
    while True:
        # The runner calls the tools Claude asks for and sends back the results, until Claude answers without one.
        async for message in chat.tool_runner(max_iterations=MAX_STEPS):
            cost += dollars(message.usage)
            for block in message.content:
                if block.type == "text" and block.text.strip():
                    show(f"\n{block.text.strip()}")
                elif block.type == "tool_use":
                    given = ", ".join(f"{k}={str(v)[:60]!r}" for k, v in block.input.items())
                    show(f"  > {block.name}({given})")
        if message.stop_reason == "refusal":
            show("\nClaude couldn't help with that. Try asking another way.")
        elif message.stop_reason == "max_tokens":
            show("\n(The answer was too long and got cut off.)")
        elif message.stop_reason == "tool_use":
            show(f"\nStopped after {MAX_STEPS} steps. Try a smaller question.")
        more = await asyncio.to_thread(ask) if ask else None
        if not more:
            return cost
        chat.append({"role": "user", "content": more})


def _ask() -> str | None:
    try:
        return input("\nYou: ").strip() or None
    except (EOFError, KeyboardInterrupt):
        return None


async def main() -> None:
    ap = argparse.ArgumentParser(description="Ask Claude to search jobs with the Sponsrly tools.")
    ap.add_argument("question", nargs="?", help="leave out to chat")
    ap.add_argument("--resume", type=Path, help="PDF, DOCX or TXT. It is sent to Claude and to the MCP server.")
    ap.add_argument("--server", help="web address of the MCP server; without it, one is started on this computer")
    args = ap.parse_args()

    resume = None
    if args.resume:
        try:
            resume = parse_resume(args.resume.name, args.resume.read_bytes()).text
        except (OSError, ValueError) as e:
            sys.exit(f"Couldn't read the resume: {e}")
    question = args.question or _ask()
    if not question:
        return

    server = args.server or StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"], cwd=ROOT)
    claude = anthropic.AsyncAnthropic(api_key=get_settings().anthropic_api_key or None)
    if not (claude.api_key or claude.auth_token or claude.credentials):
        sys.exit("The agent needs a Claude key. Put ANTHROPIC_API_KEY in backend/.env, or run `ant auth login`.")
    problem = ""
    try:
        async with Client(server) as client:
            try:
                cost = await run(question, resume, client, claude, ask=None if args.question else _ask)
                print(f"\nCost: about ${cost:.2f}")
            except anthropic.AuthenticationError:
                problem = "Claude didn't accept the key or sign-in. Check ANTHROPIC_API_KEY in backend/.env."
            except anthropic.APIError as e:
                problem = f"Claude had a problem: {e.message}"
    except* (OSError, MCPError, httpx2.HTTPError):
        problem = "Couldn't connect to the Sponsrly server. If you gave --server, check the address."
    if problem:
        sys.exit(problem)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stdin):
        stream.reconfigure(encoding="utf-8")
    asyncio.run(main())
