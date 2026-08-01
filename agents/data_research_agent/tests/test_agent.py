"""Structural + file-tool tests for the Data Research Agent.

These run offline — no Vertex/LLM calls — so they prove the code is wired correctly
(agent builds, tools registered, file parsing works and fails safely) without incurring
model cost. Live behaviour is validated separately via `adk run` / a real query.
"""

import io

import pytest
from openpyxl import Workbook

from data_research_agent.agent import root_agent, web_search_agent
from data_research_agent.tools.files import read_source_file


def test_root_agent_builds_with_expected_tools():
    assert root_agent.name == "data_research_agent"
    # Exactly two capabilities: file ingestion + the web-search sub-agent tool.
    assert len(root_agent.tools) == 2
    assert web_search_agent.name == "web_search"


def test_root_agent_instruction_carries_output_contract():
    # The fixed output headers are the contract the next agent parses — guard them.
    for header in ("ORGANIZATION", "DATA GAPS", "SOURCES", "RELEVANT AI OPPORTUNITY SIGNALS"):
        assert header in root_agent.instruction


def test_read_csv(tmp_path):
    f = tmp_path / "sales.csv"
    f.write_text("region,year,revenue\nAPAC,2024,1200\nEMEA,2024,900\n")
    result = read_source_file(str(f))
    assert result["status"] == "ok"
    assert result["kind"] == "csv"
    assert "region, year, revenue" in result["content"]
    assert "2 data row(s)" in result["content"]


def test_read_xlsx(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Q1"
    ws.append(["dept", "headcount"])
    ws.append(["ops", 42])
    f = tmp_path / "org.xlsx"
    wb.save(f)
    result = read_source_file(str(f))
    assert result["status"] == "ok"
    assert result["kind"] == "spreadsheet"
    assert "sheet: Q1" in result["content"]
    assert "dept, headcount" in result["content"]


def test_read_text(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("Organiser note: pilot AI in finance ops.")
    result = read_source_file(str(f))
    assert result["status"] == "ok"
    assert "pilot AI in finance ops" in result["content"]


def test_missing_file_returns_error_not_raise():
    result = read_source_file("/no/such/file.pdf")
    assert result["status"] == "error"
    assert "could not read file" in result["error"]


def test_image_is_reported_as_gap():
    # Images are not OCR'd by the tool; it must say so rather than pretend.
    result = read_source_file("logo.png")
    # Missing local file errors first on read; write a real one to hit the image branch.
    assert result["status"] == "error"


def test_image_branch_directs_to_native(tmp_path):
    f = tmp_path / "chart.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n fake")
    result = read_source_file(str(f))
    assert result["status"] == "error"
    assert "image" in result["error"].lower()


def test_unsupported_type_returns_error(tmp_path):
    f = tmp_path / "weird.xyz"
    f.write_text("data")
    result = read_source_file(str(f))
    assert result["status"] == "error"
    assert "unsupported" in result["error"]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
