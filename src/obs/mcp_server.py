"""obs-cli MCP server — direct vault access, zero Obsidian GUI dependency.

Every reference Obsidian MCP server (cyanheads/obsidian-mcp-server,
StevenStavrakis/obsidian-mcp, etc.) either shells out to Obsidian's Local
REST API community plugin or requires the Obsidian app running. This
server needs neither: it reuses the exact same primitives as the `obs`
CLI (see obs.cli) — direct markdown+frontmatter file manipulation — and
exposes them as native MCP tool calls instead of shell-outs.

Run standalone:
    python -m obs.mcp_server
Or register with an MCP client (stdio transport), e.g. Claude Code:
    claude mcp add obs-vault -- python -m obs.mcp_server
The vault is resolved the same way the CLI does: ~/.config/obs-cli/config.toml,
or Obsidian's own vault registry if exactly one vault is registered.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP

from obs import cli as obs_cli

mcp = FastMCP(
    "obs-vault",
    instructions=(
        "obs-vault gives direct, filesystem-first access to an Obsidian vault — "
        "no Obsidian app or Local REST API required. Notes are markdown files; "
        "wiki-links use [[Note Name]] syntax. Mutating tools are gated: "
        "delete_note requires confirm=true, and rename_note / delete_note accept "
        "dry_run=true to preview the change (backlinks that would break, files "
        "that would move) before anything is written. Prefer a dry run before any "
        "vault-wide change. Read notes via the obs://note/{path} resource instead "
        "of a tool call when you only need their content."
    ),
)


def _jsonify(value: Any) -> Any:
    """Recursively convert ruamel CommentedMap/CommentedSeq and
    date/datetime scalars into plain JSON-serializable types. ruamel
    round-trips a bare `created: 2026-01-01` to a real datetime.date —
    json can't serialize that without this."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _jsonify(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonify(v) for v in value]
    return value


def _vault() -> Path:
    return obs_cli._resolve_vault(obs_cli._load_config())


def _resolve_note(vault: Path, title: str) -> Path:
    p = obs_cli._find_note(vault, title)
    if p:
        return p
    slug_low = obs_cli._safe_filename(title).lower()
    ambiguous = sorted(p for p in vault.rglob("*.md") if p.stem.lower() == slug_low)
    if len(ambiguous) > 1:
        rels = ", ".join(str(c.relative_to(vault)) for c in ambiguous)
        raise ValueError(
            f"ambiguous note title '{title}' — matches {len(ambiguous)} files: {rels}. "
            f"Qualify with a folder, e.g. '{ambiguous[0].parent.name}/{title}'"
        )
    raise ValueError(f"note not found: {title}")


@mcp.tool()
def list_notes(
    tag: Optional[str] = None,
    where: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: Optional[int] = None,
) -> dict:
    """List notes in the vault. Filter by `tag` (exact match) and/or a
    `where` expression, e.g. "tag:#project AND modified:>90d" or
    "tag:#a OR tag:#b" (OR-groups of AND-clauses; keys: tag, created,
    modified, path, content). Paginated — pass the returned
    `next_cursor` back in to get the next page; omitted means last page.
    """
    vault = _vault()
    notes = sorted(vault.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    matched = []
    for note in notes:
        _, fm, body = obs_cli._read_note(note)
        if tag:
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            if tag not in tags:
                continue
        if where and not obs_cli._match_query(vault, note, fm, body, where):
            continue
        matched.append(
            {
                "path": obs_cli._rel(vault, note),
                "title": fm.get("title") or note.stem,
                "tags": _jsonify(fm.get("tags", [])),
                "created": _jsonify(fm.get("created")),
                "modified": _jsonify(fm.get("modified")),
            }
        )
    page, next_cursor, total = obs_cli._paginate(
        matched, cursor, limit or obs_cli._DEFAULT_PAGE_SIZE, obs_cli._MAX_PAGE_SIZE
    )
    result: dict = {"notes": page, "total": total}
    if next_cursor:
        result["next_cursor"] = next_cursor
    return result


@mcp.tool()
def get_note(
    title: str,
    format: str = "full",
    heading: Optional[str] = None,
    block: Optional[str] = None,
    frontmatter_key: Optional[str] = None,
) -> dict:
    """Read a note. `format`:
    - "content": raw markdown body (no frontmatter)
    - "full": body + frontmatter + path (default)
    - "map": document map — headings (with level), block-ref ids, frontmatter keys
    - "section": one addressable section — requires `heading`, `block`, or `frontmatter_key`
    """
    vault = _vault()
    note = _resolve_note(vault, title)

    if format == "map":
        return _jsonify(obs_cli._document_map(vault, note))

    if format == "section":
        text = note.read_text(errors="replace")
        lines = text.splitlines()
        fence_mask = obs_cli._compute_fence_mask(lines)
        if heading:
            rng = obs_cli._find_heading_range(lines, fence_mask, heading)
            if not rng:
                raise ValueError(f"heading not found: {heading}")
            start, end, _level = rng
            return {"path": obs_cli._rel(vault, note), "content": "\n".join(lines[start:end]).rstrip()}
        if block:
            rng = obs_cli._find_block_range(lines, fence_mask, block)
            if not rng:
                raise ValueError(f"block not found: ^{block}")
            start, end = rng
            return {"path": obs_cli._rel(vault, note), "content": "\n".join(lines[start:end]).rstrip()}
        if frontmatter_key:
            _, fm, _ = obs_cli._read_note(note)
            if frontmatter_key not in fm:
                raise ValueError(f"frontmatter field not found: {frontmatter_key}")
            return {"path": obs_cli._rel(vault, note), "value": _jsonify(fm[frontmatter_key])}
        raise ValueError("format='section' requires heading, block, or frontmatter_key")

    _, fm, body = obs_cli._read_note(note)
    result = {"path": obs_cli._rel(vault, note), "frontmatter": _jsonify(dict(fm))}
    if format == "full":
        result["body"] = body
    elif format == "content":
        return {"path": result["path"], "content": body}
    else:
        raise ValueError(f"unknown format: {format}")
    return result


@mcp.tool()
def search_notes(query: str, cursor: Optional[str] = None, limit: Optional[int] = None) -> dict:
    """Full-text search across the vault (ripgrep if available, else
    grep) plus filename matching, ranked by hit count. Paginated."""
    vault = _vault()
    use_rg = obs_cli.shutil.which("rg")
    content_hits: dict = {}
    import subprocess

    cmd = (
        ["rg", "--line-number", "--color=never", "--smart-case", "--glob", "*.md", "--", query, str(vault)]
        if use_rg
        else ["grep", "-rn", "--include=*.md", "-i", "--", query, str(vault)]
    )
    r = subprocess.run(cmd, capture_output=True, text=True)
    for line in r.stdout.strip().splitlines():
        parts = line.split(":", 2)
        if len(parts) < 3:
            continue
        rel = obs_cli._rel(vault, Path(parts[0]))
        content_hits.setdefault(rel, []).append({"line": int(parts[1]), "text": parts[2].strip()})

    name_hits = sorted(
        str(p.relative_to(vault)) for p in vault.rglob("*.md") if query.lower() in p.stem.lower()
    )
    all_keys = set(content_hits) | set(name_hits)
    ranked = sorted(all_keys, key=lambda k: (len(content_hits.get(k, [])), k in name_hits), reverse=True)
    results = [{"path": k, "hits": content_hits.get(k, [])} for k in ranked]

    page, next_cursor, total = obs_cli._paginate(
        results, cursor, limit or obs_cli._DEFAULT_PAGE_SIZE, obs_cli._MAX_PAGE_SIZE
    )
    out: dict = {"results": page, "total": total}
    if next_cursor:
        out["next_cursor"] = next_cursor
    return out


@mcp.tool()
def write_note(title: str, content: str, tags: Optional[list[str]] = None, overwrite: bool = False) -> dict:
    """Create a note, or fully replace one if `overwrite=True`. Refuses
    to clobber an existing file when `overwrite` is false — use
    patch_note for in-place edits instead."""
    vault = _vault()
    slug = obs_cli._safe_filename(title)
    path = vault / f"{slug}.md"
    if path.exists() and not overwrite:
        raise ValueError(f"note already exists: {slug}.md (pass overwrite=true, or use patch_note)")
    before_size = path.stat().st_size if path.exists() else 0
    fm = {"title": title, "created": date.today().isoformat(), "tags": tags or []}
    obs_cli._write_note(path, fm, content)
    after_size = path.stat().st_size
    return {
        "path": obs_cli._rel(vault, path),
        "created": before_size == 0,
        "previous_size_bytes": before_size,
        "current_size_bytes": after_size,
    }


@mcp.tool()
def patch_note(
    title: str,
    operation: str,
    content: str,
    heading: Optional[str] = None,
    block: Optional[str] = None,
    frontmatter_key: Optional[str] = None,
    create_if_missing: bool = False,
) -> dict:
    """Surgically append/prepend/replace a heading (supports nested
    'Parent::Child'), a `^block-id` paragraph, or a frontmatter field —
    everything else in the note is left untouched. Replacing a heading
    preserves the heading line itself; replacing a block preserves the
    `^block-id` anchor even if `content` omits it (so other notes'
    links to it don't silently break). `operation`: append | prepend |
    replace.
    """
    vault = _vault()
    note = _resolve_note(vault, title)
    before_size = note.stat().st_size
    targets = [t for t in (heading, block, frontmatter_key) if t]
    if len(targets) != 1:
        raise ValueError("specify exactly one of heading, block, frontmatter_key")

    if frontmatter_key:
        if operation not in ("replace", "append"):
            raise ValueError(f"frontmatter_key only supports replace/append, not {operation}")
        _, fm, body = obs_cli._read_note(note)
        if operation == "replace":
            fm[frontmatter_key] = content
        else:
            existing = fm.get(frontmatter_key, "")
            fm[frontmatter_key] = f"{existing}{content}" if existing else content
        fm["modified"] = date.today().isoformat()
        obs_cli._write_note(note, fm, body)
        after_size = note.stat().st_size
        return {"path": obs_cli._rel(vault, note), "previous_size_bytes": before_size, "current_size_bytes": after_size}

    text = note.read_text(errors="replace")
    trailing_nl = text.endswith("\n")
    lines = text.splitlines()
    fence_mask = obs_cli._compute_fence_mask(lines)
    content_lines = content.splitlines()

    if heading:
        rng = obs_cli._find_heading_range(lines, fence_mask, heading)
        if rng is None:
            if not create_if_missing:
                raise ValueError(f"heading not found: {heading} (pass create_if_missing=true to add it)")
            label = heading.split("::")[-1]
            pad = [""] if lines and lines[-1].strip() else []
            new_lines = lines + pad + [f"## {label}", ""] + content_lines
        else:
            start, end, _level = rng
            if operation == "replace":
                new_lines = lines[: start + 1] + content_lines + lines[end:]
            elif operation == "prepend":
                new_lines = lines[: start + 1] + content_lines + lines[start + 1 :]
            elif operation == "append":
                new_lines = lines[:end] + content_lines + lines[end:]
            else:
                raise ValueError(f"unknown operation: {operation}")
    else:
        rng = obs_cli._find_block_range(lines, fence_mask, block)
        if rng is None:
            raise ValueError(f"block not found: ^{block}")
        start, end = rng
        if operation == "replace":
            marker = f"^{block}"
            new_content_lines = list(content_lines)
            if not any(marker in cl for cl in new_content_lines):
                if new_content_lines:
                    new_content_lines[-1] = new_content_lines[-1].rstrip() + f" {marker}"
                else:
                    new_content_lines = [marker]
            new_lines = lines[:start] + new_content_lines + lines[end:]
        elif operation == "prepend":
            new_lines = lines[:start] + content_lines + lines[start:]
        elif operation == "append":
            new_lines = lines[:end] + content_lines + lines[end:]
        else:
            raise ValueError(f"unknown operation: {operation}")

    note.write_text("\n".join(new_lines) + ("\n" if trailing_nl else ""))
    after_size = note.stat().st_size
    return {"path": obs_cli._rel(vault, note), "previous_size_bytes": before_size, "current_size_bytes": after_size}


@mcp.tool()
def manage_frontmatter(title: str, action: str, field: Optional[str] = None, value: Optional[str] = None) -> dict:
    """Get or set a frontmatter field. `action`: "get" (all fields if
    `field` omitted) or "set" (requires `field` and `value`). Writes
    round-trip through ruamel.yaml — untouched keys keep their original
    comments, order, and formatting."""
    vault = _vault()
    note = _resolve_note(vault, title)
    _, fm, body = obs_cli._read_note(note)

    if action == "get":
        if field:
            if field not in fm:
                raise ValueError(f"frontmatter field not found: {field}")
            return {"path": obs_cli._rel(vault, note), field: _jsonify(fm[field])}
        return {"path": obs_cli._rel(vault, note), "frontmatter": _jsonify(dict(fm))}

    if action == "set":
        if not field or value is None:
            raise ValueError("action='set' requires both field and value")
        fm[field] = value
        fm["modified"] = date.today().isoformat()
        obs_cli._write_note(note, fm, body)
        return {"path": obs_cli._rel(vault, note), field: value}

    raise ValueError(f"unknown action: {action}")


@mcp.tool()
def manage_tags(
    action: str,
    location: str = "frontmatter",
    old_tag: Optional[str] = None,
    new_tag: Optional[str] = None,
) -> dict:
    """List, rename, or merge tags vault-wide. `location`: frontmatter |
    inline | both — inline scans body `#tags`, code-fence/inline-code
    protected. `action`: "list", "rename" (old_tag -> new_tag), "merge"
    (same as rename but semantically for consolidating near-duplicates).
    """
    vault = _vault()
    want_fm = location in ("frontmatter", "both")
    want_inline = location in ("inline", "both")

    if action == "list":
        counts: dict = {}
        for p in vault.rglob("*.md"):
            _, fm, body = obs_cli._read_note(p)
            if want_fm:
                tags = fm.get("tags", [])
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(",")]
                for t in tags:
                    counts[str(t)] = counts.get(str(t), 0) + 1
            if want_inline:
                for t in obs_cli._list_inline_tags(body):
                    counts[t] = counts.get(t, 0) + 1
        return {"tags": [{"tag": t, "count": c} for t, c in sorted(counts.items(), key=lambda x: -x[1])]}

    if action in ("rename", "merge"):
        if not old_tag or not new_tag:
            raise ValueError("rename/merge require old_tag and new_tag")
        updated = 0
        for p in vault.rglob("*.md"):
            _, fm, body = obs_cli._read_note(p)
            touched = False
            if want_fm:
                tags = fm.get("tags", [])
                if isinstance(tags, str):
                    tags = [t.strip() for t in tags.split(",")]
                if isinstance(tags, list) and old_tag in tags:
                    new_tags = [t for t in tags if t != old_tag]
                    if new_tag not in new_tags:
                        new_tags.append(new_tag)
                    fm["tags"] = new_tags
                    touched = True
            if want_inline:
                body, n = obs_cli._rename_inline_tag(body, old_tag, new_tag)
                if n:
                    touched = True
            if touched:
                fm["modified"] = date.today().isoformat()
                obs_cli._write_note(p, fm, body)
                updated += 1
        return {"old_tag": old_tag, "new_tag": new_tag, "notes_updated": updated}

    raise ValueError(f"unknown action: {action}")


@mcp.tool()
def get_links(title: str) -> dict:
    """Incoming and outgoing wiki-links for a note, using strict
    resolution (exact/case-insensitive stem, or path-suffix for nested
    `[[folder/Note]]` links — never a fuzzy substring match, which
    could invent a link edge that was never written)."""
    vault = _vault()
    note = _resolve_note(vault, title)
    notes = sorted(vault.rglob("*.md"))
    outgoing, unresolved = obs_cli._build_link_graph(vault, notes)

    incoming = sorted(
        (obs_cli._rel(vault, p) for p, targets in outgoing.items() if note in targets and p != note)
    )
    return {
        "path": obs_cli._rel(vault, note),
        "incoming": incoming,
        "outgoing": [obs_cli._rel(vault, p) for p in outgoing.get(note, [])],
        "broken_outgoing": unresolved.get(note, []),
    }


@mcp.tool()
def list_orphans() -> dict:
    """Notes with no incoming links (excludes Daily/Templates/.obsidian)."""
    vault = _vault()
    notes = sorted(vault.rglob("*.md"))
    outgoing, _unresolved = obs_cli._build_link_graph(vault, notes)
    incoming = {t for targets in outgoing.values() for t in targets}
    orphans = [
        obs_cli._rel(vault, p)
        for p in notes
        if p.parent.name not in ("Daily", "Templates", ".obsidian") and p not in incoming
    ]
    return {"orphans": orphans, "count": len(orphans)}


@mcp.tool()
def delete_note(title: str, confirm: bool = False, dry_run: bool = False) -> dict:
    """Permanently delete a note. Requires confirm=true — there is no
    TTY in an MCP session to prompt interactively, so this always
    requires an explicit, non-default confirmation. Set dry_run=true to
    preview the referrers that would become broken links (no deletion)."""
    vault = _vault()
    note = _resolve_note(vault, title)
    rel = obs_cli._rel(vault, note)
    notes = sorted(vault.rglob("*.md"))
    outgoing, _unresolved = obs_cli._build_link_graph(vault, notes)
    referrers = sorted(
        obs_cli._rel(vault, p) for p, targets in outgoing.items() if note in targets and p != note
    )
    if dry_run:
        return {"dry_run": True, "path": rel, "would_break_referrers": referrers}
    if not confirm:
        raise ValueError("refusing to delete without confirm=true")
    size = note.stat().st_size
    note.unlink()
    return {"path": rel, "deleted_bytes": size, "now_broken_referrers": referrers}


@mcp.tool()
def rename_note(old_title: str, new_title: str, fix_links: bool = True, dry_run: bool = False) -> dict:
    """Rename a note and, by default, update every [[wiki-link]] across
    the vault that pointed to its old filename. Set dry_run=true to preview
    the move and the backlinks that would break — no files are touched."""
    vault = _vault()
    old_path = _resolve_note(vault, old_title)
    old_slug = old_path.stem
    new_slug = obs_cli._safe_filename(new_title)
    new_path = old_path.with_stem(new_slug)
    if new_path.exists() and old_path != new_path:
        raise ValueError(f"target already exists: {obs_cli._rel(vault, new_path)}")

    if dry_run:
        notes = sorted(vault.rglob("*.md"))
        outgoing, _unresolved = obs_cli._build_link_graph(vault, notes)
        referrers = sorted(
            obs_cli._rel(vault, p)
            for p, targets in outgoing.items()
            if old_path in targets and p != old_path
        )
        return {
            "dry_run": True,
            "old_path": f"{old_slug}.md",
            "new_path": obs_cli._rel(vault, new_path),
            "would_update_backlinks": referrers if fix_links else [],
        }

    _, fm, body = obs_cli._read_note(old_path)
    fm["title"] = new_title
    fm["modified"] = date.today().isoformat()
    obs_cli._write_note(new_path, fm, body)
    if old_path != new_path:
        old_path.unlink()

    fixed = obs_cli._rename_wikilinks(vault, old_slug, new_slug) if fix_links else 0
    return {"old_path": f"{old_slug}.md", "new_path": obs_cli._rel(vault, new_path), "links_fixed": fixed}


@mcp.tool()
def doctor() -> dict:
    """Vault health check: broken wiki-links (strict resolution), notes
    missing frontmatter, stale notes (>90d with no `modified` field),
    and orphan count."""
    vault = _vault()
    notes = sorted(vault.rglob("*.md"))
    outgoing, unresolved = obs_cli._build_link_graph(vault, notes)

    broken = [
        {"path": obs_cli._rel(vault, p), "target": t}
        for p, targets in unresolved.items()
        for t in targets
    ]
    no_fm = [obs_cli._rel(vault, p) for p in notes if not obs_cli._FM_RE.match(p.read_text(errors="replace"))]

    from datetime import timedelta

    stale = []
    cutoff = date.today() - timedelta(days=90)
    for p in notes:
        _, fm, _ = obs_cli._read_note(p)
        created = fm.get("created")
        if created and not fm.get("modified"):
            try:
                if date.fromisoformat(str(created)) < cutoff:
                    stale.append(obs_cli._rel(vault, p))
            except (ValueError, TypeError):
                pass

    incoming = {t for targets in outgoing.values() for t in targets}
    orphan_count = len([p for p in notes if p not in incoming])

    return {
        "broken_links": broken,
        "notes_without_frontmatter": no_fm,
        "stale_notes": stale,
        "orphan_count": orphan_count,
        "healthy": not broken and not no_fm and not stale,
    }


@mcp.resource("obs://note/{path}")
def note_resource(path: str) -> str:
    """Read a single note by its vault-relative path (e.g. 'Projects/Foo.md').

    Exposes the vault as addressable content so MCP clients can read a note
    via its URI instead of a tool call."""
    vault = _vault()
    p = (vault / path).resolve()
    if not str(p).startswith(str(vault)) or not p.exists():
        return f"# not found\n\nNo note at {path}"
    return p.read_text(errors="replace")


@mcp.resource("obs://daily/{day}")
def daily_resource(day: str) -> str:
    """Read a daily note for ISO date {day} (e.g. 2026-07-19)."""
    vault = _vault()
    p = (vault / "Daily" / f"{day}.md").resolve()
    if not p.exists():
        return f"# no daily note for {day}"
    return p.read_text(errors="replace")


@mcp.resource("obs://tag/{tag}")
def tag_resource(tag: str) -> str:
    """List all notes carrying #tag as a markdown index."""
    vault = _vault()
    lines = [f"# Notes tagged #{tag}", ""]
    for p in sorted(vault.rglob("*.md")):
        _, fm, _ = obs_cli._read_note(p)
        tags = fm.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        if tag in tags:
            lines.append(f"- {obs_cli._rel(vault, p)}")
    return "\n".join(lines) + "\n"


@mcp.prompt()
def daily_review() -> str:
    """Workflow: review today's captures and file them as linked notes."""
    return (
        "Daily review workflow:\n"
        "1. Read obs://daily/{today} to see today's captures (resource, not a tool).\n"
        "2. For each capture, write_note() with a descriptive title + tags.\n"
        "3. Connect notes with [[wiki-links]] so they appear in get_links().\n"
        "4. Run doctor() to confirm no broken links were introduced.\n"
        "Prefer dry_run=true on rename_note/delete_note until the plan is confirmed."
    )


@mcp.prompt()
def link_note(title: str) -> str:
    """Workflow: connect an existing note into the graph by finding link targets."""
    return (
        f"Connect '{title}' into the knowledge graph:\n"
        f"1. get_note('{title}') to see its content.\n"
        f"2. search_notes for related topics and decide [[wiki-links]].\n"
        f"3. patch_note('{title}', 'replace', content, frontmatter_key='linked') to flag it reviewed.\n"
        f"4. get_links('{title}') to verify incoming/outgoing connections.\n"
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
