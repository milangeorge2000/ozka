"""Plugins connect Ozka to MCP servers. Each one is a JSON file in this folder or in `~/.ozka/plugins`.

Nothing is loaded unless the user names it. Plugin files inside the opened project are never used,
because an untrusted repository could then start programs on this machine.
"""

import asyncio
import base64
import json
import os
import re
from pathlib import Path
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient

FOLDERS = [Path.home() / ".ozka" / "plugins", Path(__file__).parent]
CONNECT_TIMEOUT = 30
CALL_TIMEOUT = 120


class PluginError(Exception):
    """A plugin that is missing, badly written, not set up or not reachable."""


def available() -> dict[str, str]:
    """Every plugin's name and description."""
    files = {file.stem: file for folder in reversed(FOLDERS) for file in sorted(folder.glob("*.json"))}
    return {name: _read(file).get("description", "") for name, file in sorted(files.items())}


def _read(file: Path) -> dict:
    try:
        config = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(config["mcpServers"], dict):
            raise TypeError("mcpServers must be an object")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PluginError(f"{file} is not a valid plugin file: {error}") from error
    return config


def _setting(name: str) -> str:
    if value := os.environ.get(name):
        return value
    raise PluginError(f"set {name} in Ozka's .env file first")


def _fill(value):
    """Replace ${NAME} with that environment variable, at any depth."""
    if isinstance(value, str):
        return re.sub(r"\$\{(\w+)\}", lambda match: _setting(match[1]), value)
    if isinstance(value, list):
        return [_fill(item) for item in value]
    if isinstance(value, dict):
        return {key: _fill(item) for key, item in value.items()}
    return value


def _connection(server: dict) -> Any:
    """Turn a standard `mcpServers` entry into what the MCP client expects."""
    server = _fill(server)
    if "command" in server:
        return {"transport": "stdio", "args": [], **{k: v for k, v in server.items() if k != "type"}}
    headers = dict(server.get("headers", {}))
    if "basicAuth" in server:
        user, token = map(_setting, server["basicAuth"])
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{token}".encode()).decode()
    return {"transport": "streamable_http", "url": server["url"], "headers": headers}


def _reason(error: BaseException) -> str:
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return f"{type(error).__name__}: {error}".splitlines()[0]


def _sync(tool: BaseTool) -> StructuredTool:
    """MCP tools are async only, and Ozka's loop is not. A failed call becomes text the model can read."""

    def call(**arguments):
        try:
            # No callbacks: the outer tool already reports this call to the log and the screen.
            return asyncio.run(asyncio.wait_for(tool.ainvoke(arguments, {"callbacks": []}), CALL_TIMEOUT))
        except Exception as error:
            return f"Error: {_reason(error)}"

    return StructuredTool(name=tool.name, description=tool.description, args_schema=tool.args_schema or {}, func=call)


def load(names: list[str]) -> tuple[list[BaseTool], set[str]]:
    """Connect to the named plugins. Returns their tools, and which of those run without asking."""
    tools: list[BaseTool] = []
    unasked: set[str] = set()
    for name in names:
        file = next((f / f"{name}.json" for f in FOLDERS if (f / f"{name}.json").is_file()), None)
        if file is None or not re.fullmatch(r"[\w-]+", name):
            raise PluginError(f"there is no plugin called {name}; try one of: {', '.join(available())}")
        config = _read(file)
        for server, entry in config["mcpServers"].items():
            try:
                client = MultiServerMCPClient({server: _connection(entry)}, tool_name_prefix=True)
                found = asyncio.run(asyncio.wait_for(client.get_tools(), CONNECT_TIMEOUT))
            except PluginError as error:
                raise PluginError(f"plugin {name}: {error}") from error
            except Exception as error:
                raise PluginError(f"plugin {name} cannot reach {server} ({_reason(error)})") from error
            wanted = {f"{server}_{tool}" for tool in config["tools"]} if "tools" in config else None
            tools += [_sync(tool) for tool in found if wanted is None or tool.name in wanted]
            unasked |= {f"{server}_{tool}" for tool in config.get("autoApprove", [])}
    return tools, unasked
