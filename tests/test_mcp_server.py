"""Smoke tests for the MCP server wrapper (obs.mcp_server).

Skips entirely if the optional `mcp` dependency isn't installed —
`pip install -e ".[mcp]"` to run these. Calls the underlying tool
functions directly (FastMCP's @mcp.tool() decorator returns the plain
function unchanged), so no actual MCP transport is needed.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from obs import cli as obs_cli  # noqa: E402
from obs import mcp_server as m  # noqa: E402


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(obs_cli, "_load_config", lambda: {"vault_path": str(tmp_path)})
    return tmp_path


def test_write_note_preserves_spaces_and_refuses_clobber(vault):
    result = m.write_note("Project Alpha", "See [[Meeting Notes]].\n")
    assert result["path"] == "Project Alpha.md"
    assert (vault / "Project Alpha.md").exists()

    with pytest.raises(ValueError, match="already exists"):
        m.write_note("Project Alpha", "oops")


def test_get_links_resolves_mutual_space_named_notes(vault):
    m.write_note("Project Alpha", "See [[Meeting Notes]].\n")
    m.write_note("Meeting Notes", "Discussed in [[Project Alpha]].\n")

    result = m.get_links("Project Alpha")
    assert result["incoming"] == ["Meeting Notes.md"]
    assert result["outgoing"] == ["Meeting Notes.md"]
    assert result["broken_outgoing"] == []
    assert m.list_orphans()["count"] == 0


def test_patch_note_heading_and_block(vault):
    m.write_note("Doc", "# Intro\n\nSome text ^intro-ref\n\n## Setup\n\nOld body.\n")
    r = m.patch_note("Doc", "replace", "New body.", heading="Setup")
    assert r["previous_size_bytes"] != r["current_size_bytes"]
    content = m.get_note("Doc", format="content")["content"]
    assert content.count("## Setup") == 1
    assert "New body." in content

    m.patch_note("Doc", "replace", "New paragraph.", block="intro-ref")
    content = m.get_note("Doc", format="content")["content"]
    assert "^intro-ref" in content  # anchor preserved even though omitted


def test_delete_note_requires_explicit_confirm(vault):
    m.write_note("Throwaway", "x\n")
    with pytest.raises(ValueError, match="confirm"):
        m.delete_note("Throwaway")
    assert (vault / "Throwaway.md").exists()

    result = m.delete_note("Throwaway", confirm=True)
    assert not (vault / "Throwaway.md").exists()
    assert result["deleted_bytes"] > 0


def test_frontmatter_json_round_trip_handles_bare_date(vault):
    m.write_note("Dated", "x\n")  # created: <today>, a bare date scalar
    result = m.get_note("Dated", format="full")
    assert isinstance(result["frontmatter"]["created"], str)  # not a raw date object


def test_doctor_reports_broken_link(vault):
    m.write_note("A", "See [[Nonexistent]].\n")
    result = m.doctor()
    assert not result["healthy"]
    assert any(b["target"] == "Nonexistent" for b in result["broken_links"])


def test_rename_dry_run_preview_only(vault):
    m.write_note("Alpha", "See [[Beta]].\n")
    m.write_note("Beta", "Back [[Alpha]].\n")
    res = m.rename_note("Alpha", "AlphaRenamed", dry_run=True)
    assert res["dry_run"] is True
    # nothing actually moved/rewritten
    assert (vault / "Alpha.md").exists()
    assert not (vault / "AlphaRenamed.md").exists()
    assert "[[Alpha]]" in (vault / "Beta.md").read_text()
    assert res["would_update_backlinks"] == ["Beta.md"]


def test_delete_dry_run_preview_only(vault):
    m.write_note("Keep", "Links to [[Doomed]].\n")
    m.write_note("Doomed", "x\n")
    res = m.delete_note("Doomed", dry_run=True)
    assert res["dry_run"] is True
    assert (vault / "Doomed.md").exists()  # untouched
    assert res["would_break_referrers"] == ["Keep.md"]


def test_resources_and_prompts_registered():
    import asyncio

    async def gather():
        rt = await m.mcp.list_resource_templates()
        pr = await m.mcp.list_prompts()
        return rt, pr

    rt, pr = asyncio.run(gather())
    assert any(str(t.uriTemplate).startswith("obs://note/") for t in rt)
    names = {p.name for p in pr}
    assert {"daily_review", "link_note"}.issubset(names)

