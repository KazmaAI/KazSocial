"""An MCP tool is allowed by its own id, and the web writes policies through the service."""

from __future__ import annotations

import pytest

from kazsocial.api.handlers import HANDLERS
from kazsocial.modules.agent.services.tools import _policy_for
from kazsocial.modules.governor.kinds import require_tool
from kazsocial.modules.governor.ports import ToolDecision, ToolPolicy, ToolTier
import kazsocial.api.library  # noqa: F401 - registers the routes


def _policy(name: str) -> ToolPolicy:
    return ToolPolicy(tool_name=name, tier=ToolTier.SAFE, decision=ToolDecision.ALLOW)


def test_an_mcp_tool_is_found_by_its_own_id_and_is_otherwise_denied() -> None:
    policy = _policy("tool.mcp.weather")
    assert _policy_for((policy,), "weather", None, None, "tool.mcp") is policy
    assert _policy_for((policy,), "tides", None, None, "tool.mcp") is None
    assert _policy_for((_policy("tool.mcp"),), "weather", None, None, "tool.mcp") is None


def test_the_id_alone_without_a_name_is_no_tool() -> None:
    with pytest.raises(Exception):
        require_tool(None, "tool.mcp.")


@pytest.mark.parametrize("method, path", [
    ("GET", "/v1/tool-policies"), ("POST", "/v1/tool-policies"),
    ("PATCH", "/v1/tool-policies/{id}"), ("DELETE", "/v1/tool-policies/{id}"),
])
def test_the_web_routes_have_handlers_that_use_the_service(method, path) -> None:
    assert HANDLERS[(method, path)].run.__module__ == "kazsocial.api.library"
