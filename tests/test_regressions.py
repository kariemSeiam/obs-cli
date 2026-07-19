"""Regression tests for the v0.2.0 correctness/safety pass.

Covers the confirmed bug (orphan/link detection breaks on filenames with
spaces, because link targets were slugified before comparison but file
stems never were) plus the new resolver's nested-path handling, the
delete confirmation gate, and the ruamel.yaml frontmatter round-trip.

Runs directly against the module (no installed binary needed):
    pytest tests/test_regressions.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from obs import cli  # noqa: E402


def _write(vault: Path, rel: str, frontmatter: str, body: str) -> Path:
    p = vault / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"---\n{frontmatter}\n---\n{body}")
    return p


def _cfg(vault: Path) -> dict:
    return {"vault_path": str(vault)}


def _run(vault: Path, argv: list[str]):
    parser = cli._build_parser()
    args = parser.parse_args(argv)
    return args.fn(args, _cfg(vault))


# ── the original bug: mutual links between space-named notes ──

def test_orphans_detects_mutual_links_with_spaces(tmp_path, capsys):
    _write(tmp_path, "Project Alpha.md", "title: Project Alpha\ncreated: 2026-01-01",
           "See [[Meeting Notes]].\n")
    _write(tmp_path, "Meeting Notes.md", "title: Meeting Notes\ncreated: 2026-01-01",
           "Discussed in [[Project Alpha]].\n")

    _run(tmp_path, ["orphans"])
    out = capsys.readouterr().out
    assert "no orphan notes" in out, f"space-named mutual links wrongly flagged as orphans:\n{out}"


def test_links_incoming_detected_with_spaces(tmp_path, capsys):
    _write(tmp_path, "Project Alpha.md", "title: Project Alpha\ncreated: 2026-01-01",
           "See [[Meeting Notes]].\n")
    _write(tmp_path, "Meeting Notes.md", "title: Meeting Notes\ncreated: 2026-01-01",
           "Discussed in [[Project Alpha]].\n")

    _run(tmp_path, ["links", "Project Alpha"])
    out = capsys.readouterr().out
    assert "Incoming (1):" in out
    assert "Meeting Notes.md" in out


# ── strict resolver: nested paths and ambiguity ──

def test_nested_path_link_resolves(tmp_path, capsys):
    _write(tmp_path, "Project Alpha.md", "title: Project Alpha\ncreated: 2026-01-01",
           "Nested ref: [[Clients/Mohamed Saied/Brief]]\n")
    _write(tmp_path, "Clients/Mohamed Saied/Brief.md", "title: Brief\ncreated: 2026-01-01",
           "Root context in [[Project Alpha]].\n")

    _run(tmp_path, ["links", "Brief"])
    out = capsys.readouterr().out
    assert "Incoming (1):" in out
    assert "Project Alpha.md" in out


def test_ambiguous_bare_stem_does_not_silently_pick_one(tmp_path, capsys):
    """Two notes share a stem in different folders; a bare [[Notes]] link
    must NOT silently resolve to either — that would invent a phantom
    edge. doctor should report it as broken (ambiguous), not linked."""
    _write(tmp_path, "A/Notes.md", "title: Notes\ncreated: 2026-01-01", "body a\n")
    _write(tmp_path, "B/Notes.md", "title: Notes\ncreated: 2026-01-01", "body b\n")
    _write(tmp_path, "Referrer.md", "title: Referrer\ncreated: 2026-01-01",
           "See [[Notes]].\n")

    _run(tmp_path, ["doctor"])
    out = capsys.readouterr().out
    assert "broken wiki-link" in out
    assert "Notes" in out


def test_doctor_flags_only_genuinely_broken_links(tmp_path, capsys):
    _write(tmp_path, "Project Alpha.md", "title: Project Alpha\ncreated: 2026-01-01",
           "See [[Meeting Notes]] and [[Nonexistent Note]].\n")
    _write(tmp_path, "Meeting Notes.md", "title: Meeting Notes\ncreated: 2026-01-01",
           "Discussed in [[Project Alpha]].\n")

    _run(tmp_path, ["doctor"])
    out = capsys.readouterr().out
    assert "1 broken wiki-link" in out
    assert "Nonexistent Note" in out
    assert "Meeting Notes" not in out.split("broken wiki-link")[1].split("\n\n")[0]


# ── frontmatter round-trip preservation (ruamel.yaml swap) ──

def test_frontmatter_set_preserves_comments_and_order(tmp_path):
    note = tmp_path / "Comment Test.md"
    note.write_text(
        "---\n"
        "title: Comment Test  # display title, don't touch\n"
        "created: 2026-01-01\n"
        "priority: 1\n"
        "tags: [a, b]\n"
        "# a full-line comment above status\n"
        "status: draft\n"
        "---\n"
        "Body text here.\n"
    )

    _run(tmp_path, ["frontmatter", "set", "status", "archived", "--note", "Comment Test"])

    after = note.read_text()
    assert "# display title, don't touch" in after
    assert "# a full-line comment above status" in after
    assert "created: 2026-01-01" in after  # bare date scalar, not rewritten
    assert "status: archived" in after
    assert "tags: [a, b]" in after  # untouched sibling keeps flow style
    # key order preserved: title still precedes created still precedes priority
    lines = [l.split(":")[0].strip() for l in after.splitlines() if ":" in l and not l.strip().startswith("#")]
    assert lines.index("title") < lines.index("created") < lines.index("priority")


# ── delete: confirmation gate ──

def test_delete_refuses_without_yes_when_not_a_tty(tmp_path):
    note = _write(tmp_path, "Throwaway.md", "title: Throwaway\ncreated: 2026-01-01", "x\n")
    with pytest.raises(SystemExit):
        _run(tmp_path, ["delete", "Throwaway"])
    assert note.exists()


def test_delete_with_yes_removes_file_and_warns_referrers(tmp_path, capsys):
    target = _write(tmp_path, "Target.md", "title: Target\ncreated: 2026-01-01", "x\n")
    _write(tmp_path, "Referrer.md", "title: Referrer\ncreated: 2026-01-01",
           "See [[Target]].\n")

    _run(tmp_path, ["delete", "Target", "--yes"])
    out = capsys.readouterr()
    assert not target.exists()
    assert "deleted" in out.out
    assert "Referrer.md" in out.err or "Referrer.md" in out.out


# ── phase 2: section addressing ──

_DOC_BODY = (
    "---\ntitle: Doc\ncreated: 2026-01-01\n---\n"
    "# Intro\n\nSome text ^intro-ref\n\n"
    "## Setup\n\n```\n## fake heading inside a fence\n```\n\n"
    "Real content under setup.\n\n### Substep\n\nDeep content.\n\n"
    "## Teardown\n\nBye.\n"
)


def test_heading_range_ignores_fenced_false_positive(tmp_path, capsys):
    (tmp_path / "Doc.md").write_text(_DOC_BODY)
    _run(tmp_path, ["section", "Doc", "--heading", "Setup"])
    out = capsys.readouterr().out
    assert "fake heading inside a fence" in out  # fence content still shown
    assert "Teardown" not in out  # but section boundary wasn't fooled by it
    assert "Real content under setup." in out


def test_nested_heading_target(tmp_path, capsys):
    (tmp_path / "Doc.md").write_text(_DOC_BODY)
    _run(tmp_path, ["section", "Doc", "--heading", "Setup::Substep"])
    out = capsys.readouterr().out
    assert "Deep content." in out
    assert "Real content under setup." not in out


def test_patch_heading_replace_preserves_heading_line(tmp_path):
    note = tmp_path / "Doc.md"
    note.write_text(_DOC_BODY)
    _run(tmp_path, ["patch", "Doc", "replace", "New body.", "--heading", "Setup"])
    after = note.read_text()
    assert after.count("## Setup") == 1  # heading not duplicated
    assert "New body." in after
    assert "## Teardown" in after  # sibling section untouched


def test_patch_block_replace_preserves_anchor_when_omitted(tmp_path):
    note = tmp_path / "Doc.md"
    note.write_text(_DOC_BODY)
    _run(tmp_path, ["patch", "Doc", "replace", "New paragraph.", "--block", "intro-ref"])
    after = note.read_text()
    assert "^intro-ref" in after  # anchor survives even though content omitted it
    assert "New paragraph." in after


def test_patch_heading_not_found_without_create_flag_errors(tmp_path):
    (tmp_path / "Doc.md").write_text(_DOC_BODY)
    with pytest.raises(SystemExit):
        _run(tmp_path, ["patch", "Doc", "append", "x", "--heading", "Nope"])


# ── phase 2: --where OR groups + new fields ──

def test_where_or_group_and_content_field(tmp_path, capsys):
    _write(tmp_path, "A.md", "title: A\ncreated: 2026-01-01\ntags: [project]", "has keyword-alpha\n")
    _write(tmp_path, "B.md", "title: B\ncreated: 2026-01-01\ntags: [urgent]", "nothing here\n")

    _run(tmp_path, ["list", "--where", "tag:#project OR tag:#urgent"])
    out = capsys.readouterr().out
    assert "A.md" in out and "B.md" in out

    _run(tmp_path, ["list", "--where", "tag:#project AND content:alpha"])
    out = capsys.readouterr().out
    assert "A.md" in out and "B.md" not in out


def test_where_path_field_matches_vault_relative_not_absolute(tmp_path, capsys):
    # tmp_path itself commonly contains letters that would false-positive
    # against a naive absolute-path substring match (regression guard).
    _write(tmp_path, "Special.md", "title: Special\ncreated: 2026-01-01", "x\n")
    _write(tmp_path, "Other.md", "title: Other\ncreated: 2026-01-01", "x\n")

    _run(tmp_path, ["list", "--where", "path:Special"])
    out = capsys.readouterr().out
    assert "Special.md" in out
    assert "Other.md" not in out


# ── phase 2: inline tags, code-fence protected ──

def test_inline_tags_skip_code_fences_and_inline_code(tmp_path, capsys):
    _write(tmp_path, "Note.md", "title: Note\ncreated: 2026-01-01\ntags: [fm-tag]",
           "Real #project tag.\n\n"
           "```python\n# comment not a tag: #define\n```\n\n"
           "Inline `#alsonotatag` skipped.\n"
           "word#nope should not count either.\n")

    _run(tmp_path, ["tags", "list", "--location", "inline"])
    out = capsys.readouterr().out
    assert "#project" in out
    assert "#define" not in out
    assert "#alsonotatag" not in out
    assert "#nope" not in out


def test_inline_tag_rename_preserves_code_fences(tmp_path):
    note = tmp_path / "Note.md"
    note.write_text(
        "---\ntitle: Note\ncreated: 2026-01-01\n---\n"
        "Real #project tag.\n\n```\n#project inside fence must not change\n```\n"
    )
    _run(tmp_path, ["tags", "rename", "project", "renamed", "--location", "inline"])
    after = note.read_text()
    assert "Real #renamed tag." in after
    assert "#project inside fence must not change" in after  # fence untouched


# ── phase 2: pagination ──

def test_pagination_round_trip(tmp_path, capsys):
    for i in range(7):
        _write(tmp_path, f"Note-{i}.md", f"title: Note {i}\ncreated: 2026-01-01", "x\n")

    _run(tmp_path, ["list", "--limit", "3"])
    out = capsys.readouterr().out
    assert "3 of 7" in out
    cursor = out.split("--cursor ")[1].split(" ")[0].strip()

    _run(tmp_path, ["list", "--limit", "3", "--cursor", cursor])
    out2 = capsys.readouterr().out
    assert "3 of 7" in out2

    with pytest.raises(SystemExit):
        _run(tmp_path, ["list", "--cursor", "not-a-valid-cursor"])


# ── frontmatter --json + bare date scalars ──

def test_frontmatter_get_json_handles_bare_date(tmp_path, capsys):
    """ruamel round-trips bare `created: 2026-01-01` to a real
    datetime.date, which json.dumps can't serialize without help."""
    _write(tmp_path, "X.md", "title: X\ncreated: 2026-01-01", "body\n")
    _run(tmp_path, ["frontmatter", "get", "--note", "X", "--json"])
    out = capsys.readouterr().out
    parsed = __import__("json").loads(out)
    assert parsed["created"] == "2026-01-01"


# ── filename creation must not reintroduce the link-resolution bug ──

def test_new_note_preserves_spaces_in_filename(tmp_path):
    """cmd_new used to hyphenate titles into filenames (Project Alpha ->
    Project-Alpha.md), which doesn't match how a natural [[Project Alpha]]
    wikilink would be written — silently breaking incoming-link/orphan
    detection for every note the tool itself creates. Filenames must
    preserve spaces, mirroring Obsidian's own convention."""
    _run(tmp_path, ["new", "Project Alpha", "--no-edit"])
    assert (tmp_path / "Project Alpha.md").exists()
    assert not (tmp_path / "Project-Alpha.md").exists()


def test_new_note_strips_only_filesystem_illegal_chars(tmp_path):
    _run(tmp_path, ["new", 'Bad: Name/Test*?"<>|', "--no-edit"])
    created = list(tmp_path.glob("Bad*"))
    assert len(created) == 1
    assert created[0].name == "Bad Name Test.md"


# ── note lookup: ambiguous bare titles must not silently pick one ──

def test_ambiguous_note_title_refuses_with_clear_error(tmp_path, capsys):
    """.venom/ scaffolding repeats CONTEXT.md/MEMORY.md across many
    project folders. A bare --note CONTEXT must not silently resolve to
    whichever one rglob happens to list first."""
    _write(tmp_path, "A/CONTEXT.md", "title: CONTEXT", "A's context.\n")
    _write(tmp_path, "B/CONTEXT.md", "title: CONTEXT", "B's context.\n")

    with pytest.raises(SystemExit):
        _run(tmp_path, ["frontmatter", "get", "title", "--note", "CONTEXT"])
    err = capsys.readouterr().err
    assert "ambiguous" in err
    assert "A/CONTEXT.md" in err and "B/CONTEXT.md" in err


def test_path_qualified_note_lookup_disambiguates(tmp_path, capsys):
    _write(tmp_path, "A/CONTEXT.md", "title: CONTEXT", "A's context.\n")
    _write(tmp_path, "B/CONTEXT.md", "title: CONTEXT", "B's context.\n")

    _run(tmp_path, ["section", "A/CONTEXT", "--frontmatter", "title"])
    out = capsys.readouterr().out
    assert "CONTEXT" in out  # resolved without raising

    _run(tmp_path, ["section", "B/CONTEXT", "--frontmatter", "title"])
    out2 = capsys.readouterr().out
    assert "CONTEXT" in out2


def test_unambiguous_bare_title_still_resolves(tmp_path, capsys):
    _write(tmp_path, "Only.md", "title: Only", "content\n")
    _run(tmp_path, ["frontmatter", "get", "title", "--note", "Only"])
    out = capsys.readouterr().out
    assert "Only" in out


def test_rename_dry_run_touches_nothing(tmp_path, capsys):
    """Regression: `obs rename --dry-run` must NOT move the file or rewrite
    links. This is the safety fix ported from the session work — a dry run
    used to gate only the link rewrite while still moving the note."""
    _write(tmp_path, "Alpha.md", "title: Alpha", "Link [[Beta]].\n")
    _write(tmp_path, "Beta.md", "title: Beta", "Back [[Alpha]].\n")
    _run(tmp_path, ["rename", "Alpha", "AlphaRenamed", "--dry-run"])
    # file must NOT have moved
    assert (tmp_path / "Alpha.md").exists()
    assert not (tmp_path / "AlphaRenamed.md").exists()
    # links must NOT have changed
    assert "[[Alpha]]" in (tmp_path / "Beta.md").read_text()


def test_rename_applies_move_and_links(tmp_path, capsys):
    """Counterpart: without --dry-run, rename moves the note and rewrites links."""
    _write(tmp_path, "Alpha.md", "title: Alpha", "Link [[Beta]].\n")
    _write(tmp_path, "Beta.md", "title: Beta", "Back [[Alpha]].\n")
    _run(tmp_path, ["rename", "Alpha", "AlphaRenamed"])
    assert (tmp_path / "AlphaRenamed.md").exists()
    assert not (tmp_path / "Alpha.md").exists()
    assert "[[AlphaRenamed]]" in (tmp_path / "Beta.md").read_text()
