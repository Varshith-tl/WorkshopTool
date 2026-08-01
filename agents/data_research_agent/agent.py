"""Data Research Agent — Agent 1 of the Enterprise AI Workshop pipeline.

Exposes ``root_agent`` for the ADK runtime (``adk run`` / ``adk web``) and for
``adk deploy agent_engine``. The root agent carries the master research prompt and reaches
the web through a dedicated ``web_search`` sub-agent (Google Search grounding, wrapped as an
``AgentTool``) plus the ``read_source_file`` ingestion tool.

Why a search sub-agent instead of putting ``google_search`` on the root directly: Gemini does
not allow the built-in Google Search grounding tool to coexist with custom function tools on
the *same* agent. Wrapping search in its own agent and exposing it via ``AgentTool`` is the
supported way to have both grounded search and file ingestion on one agent.
"""

from __future__ import annotations

import os

from google.adk.agents import Agent
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool

from .prompt import RESEARCH_INSTRUCTION, SEARCH_INSTRUCTION
from .tools.files import read_source_file

# Model is overridable via env so the deploy target can be tuned without a code change.
MODEL = os.environ.get("DATA_RESEARCH_MODEL", "gemini-2.5-pro")

# Sub-agent: grounded web search only. Kept minimal so Gemini's built-in tool restriction
# (no built-in tool alongside function tools) is never triggered.
web_search_agent = Agent(
    model=MODEL,
    name="web_search",
    description="Runs a single grounded Google Search query and returns factual findings with source URLs.",
    instruction=SEARCH_INSTRUCTION,
    tools=[google_search],
)

# Root agent: the Data Research Agent proper.
root_agent = Agent(
    model=MODEL,
    name="data_research_agent",
    description=(
        "Turns organiser-provided material and web research about a target organization into "
        "a single fixed-format research brief for the Workshop Creation Agent."
    ),
    instruction=RESEARCH_INSTRUCTION,
    tools=[
        read_source_file,
        AgentTool(agent=web_search_agent),
    ],
)
