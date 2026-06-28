#!/usr/bin/env python3
"""
obs — Obsidian CLI
═══════════════════════════════════════════
A CLI for Obsidian vaults. Works with the filesystem directly —
reads/writes markdown files in the vault directory, and opens
notes in the Obsidian GUI via the obsidian:// URI scheme.

Supports: capture, daily notes, frontmatter management,
wiki-link-renaming, graph queries, git integration, and fzf.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, NoReturn, Optional, Sequence, Tuple
from urllib.parse import quote

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

try:
    import tomllib
except ImportError:
    tomllib = None  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════════════════
# ANSI / output helpers
# ═══════════════════════════════════════════════════════════════════════════

_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_ITALIC = "\033[3m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_CYAN = "\033[36m"
_MAGENTA = "\033[35m"
_RED = "\033[31m"
_BLUE = "\033[34m"

_NO_COLOR = not sys.stdout.isatty() or bool(os.environ.get("NO_COLOR"))


def _c(text: str, *codes: str) -> str:
    return text if _NO_COLOR else "".join(codes) + text + _RESET


def _ok(msg: str) -> None:
    print(_c("✓", _GREEN, _BOLD), msg)


def _warn(msg: str) -> None:
    print(_c("⚠", _YELLOW, _BOLD), _c(msg, _YELLOW), file=sys.stderr)


def _err(msg: str) -> None:
    print(_c("✗", _RED, _BOLD), _c(msg, _RED), file=sys.stderr)


def _die(msg: str, code: int = 1) -> NoReturn:
    _err(msg)
    sys.exit(code)


# ═══════════════════════════════════════════════════════════════════════════
# Config — TOML preferred, JSON fallback
# ═══════════════════════════════════════════════════════════════════════════

CONFIG_DIR = Path.home() / ".config" / "obs-cli"
CONFIG_TOML = CONFIG_DIR / "config.toml"
CONFIG_JSON = CONFIG_DIR / "config.json"
OBSIDIAN_REG = (
    Path.home()
    / ".var"
    / "app"
    / "md.obsidian.Obsidian"
    / "config"
    / "obsidian"
    / "obsidian.json"
)


def _read_toml(path: Path) -> dict:
    if tomllib:
        return tomllib.loads(path.read_text())
    # fallback: parse line-based subset
    import configparser
    cp = configparser.ConfigParser()
    cp.read_string(path.read_text())
    return {s: dict(cp[s]) for s in cp.sections()}


def _format_toml(data: dict) -> str:
    """Minimal TOML serializer for our config shape."""
    lines: list[str] = []
    for key in sorted(data.keys()):
        val = data[key]
        if isinstance(val, dict):
            lines.append(f"\n[{key}]")
            for k, v in val.items():
                lines.append(f'{k} = "{v}"')
        elif isinstance(val, bool):
            lines.append(f'{key} = {"true" if val else "false"}')
        elif isinstance(val, (int, float)):
            lines.append(f"{key} = {val}")
        else:
            lines.append(f'{key} = "{val}"')
    return "\n".join(lines)


def _load_config() -> dict:
    if CONFIG_TOML.exists():
        try:
            return _read_toml(CONFIG_TOML)
        except Exception as exc:
            _warn(f"bad config.toml: {exc}")
    if CONFIG_JSON.exists():
        try:
            return json.loads(CONFIG_JSON.read_text())
        except json.JSONDecodeError as exc:
            _warn(f"bad config.json: {exc}")
    return {}


def _save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_TOML.write_text(_format_toml(cfg))


def _discover_vaults() -> Dict[str, Path]:
    """Read Obsidian's own registry to find all known vaults."""
    vaults: Dict[str, Path] = {}
    if OBSIDIAN_REG.exists():
        try:
            reg = json.loads(OBSIDIAN_REG.read_text())
            for _uid, info in reg.get("vaults", {}).items():
                vpath = Path(info["path"]).expanduser().resolve()
                if vpath.exists():
                    vaults[vpath.name] = vpath
        except Exception:
            pass
    return vaults


def _resolve_vault(cfg: dict) -> Path:
    """Resolve vault path from config or auto-discovery."""
    # 1. explicit config
    raw = cfg.get("vault_path") or cfg.get("vaults", {}).get("default", {}).get("path")
    if raw:
        p = Path(raw).expanduser().resolve()
        if p.exists():
            return p
        _die(f"configured vault not found: {p}")

    # 2. auto-discover from Obsidian registry
    discovered = _discover_vaults()
    if len(discovered) == 1:
        return next(iter(discovered.values()))
    elif len(discovered) > 1:
        _die(
            f"multiple vaults found: {', '.join(discovered)}. "
            "Run: obs config --vault <path>"
        )

    _die("no vault found. Run: obs config --vault <path>")


# ═══════════════════════════════════════════════════════════════════════════
# Frontmatter helpers
# ═══════════════════════════════════════════════════════════════════════════

_FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---", re.DOTALL)


def _parse_fm(text: str) -> dict:
    """Parse YAML frontmatter. Uses PyYAML if available, else regex."""
    m = _FM_RE.match(text)
    if not m:
        return {}
    raw = m.group(1)
    if yaml:
        try:
            result = yaml.safe_load(raw)
            return result if isinstance(result, dict) else {}
        except yaml.YAMLError:
            pass
    # fallback: minimal key-value parser
    result: dict = {}
    for line in raw.splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if val.startswith("[") and val.endswith("]"):
            items = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            result[key] = items
        else:
            result[key] = val
    return result


def _make_fm(fields: dict) -> str:
    """Build frontmatter block from a dict."""
    raw = yaml.safe_dump(fields, default_flow_style=False, allow_unicode=True).strip() if yaml else ""
    if not raw:
        lines = ["---"]
        for k, v in fields.items():
            if isinstance(v, list):
                lines.append(f"{k}: [{', '.join(v)}]")
            elif isinstance(v, bool):
                lines.append(f"{k}: {'true' if v else 'false'}")
            else:
                lines.append(f"{k}: {v}")
        raw = "\n".join(lines)
    return f"---\n{raw}\n---"


def _read_note(path: Path) -> Tuple[str, dict, str]:
    """Read a note file → (full_text, frontmatter_dict, body)."""
    text = path.read_text(errors="replace")
    m = _FM_RE.match(text)
    if m:
        body = text[m.end():].lstrip("\n")
        fm = _parse_fm(text)
    else:
        fm = {}
        body = text
    return text, fm, body


def _write_note(path: Path, fm: dict, body: str) -> None:
    """Write a note with frontmatter block + body."""
    content = _make_fm(fm) + "\n" + body
    path.write_text(content)


def _slugify(title: str) -> str:
    return re.sub(r"[^\w\s-]", "", title).strip().replace(" ", "-")


def _find_note(vault: Path, query: str) -> Optional[Path]:
    """Resolve a query to a note path. Supports slug, stem, substring."""
    slug = _slugify(query)
    candidates = sorted(vault.rglob("*.md"))

    # exact slug match
    for p in candidates:
        if p.stem == slug:
            return p
    # case-insensitive
    low = slug.lower()
    for p in candidates:
        if p.stem.lower() == low:
            return p
    # substring
    low_q = query.lower()
    for p in candidates:
        if low_q in p.stem.lower():
            return p
    return None


def _note_path(vault: Path, query: str) -> Path:
    p = _find_note(vault, query)
    if p:
        return p
    _die(f"note not found: {query}")


# ═══════════════════════════════════════════════════════════════════════════
# Wiki-link utilities
# ═══════════════════════════════════════════════════════════════════════════

_WIKI_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]]*)?(?:\|[^\]]*)?\]\]")


def _extract_wikilinks(text: str) -> List[str]:
    """Extract all [[wiki-link]] targets from text."""
    return [m.group(1).strip() for m in _WIKI_RE.finditer(text)]


def _rename_wikilinks(vault: Path, old_slug: str, new_slug: str, dry_run: bool = False) -> int:
    """Update all [[Old Slug]] → [[New Slug]] across the vault."""
    count = 0
    old_stem = old_slug
    new_stem = new_slug
    for p in vault.rglob("*.md"):
        text = p.read_text(errors="replace")
        updated = text
        # match both [[Old Slug]] and [[Old Slug|display]]
        pattern = re.compile(
            r"\[\[" + re.escape(old_stem) + r"(#[^\]]*)?(?:\|([^\]]*))?\]\]"
        )
        def _replacer(m: re.Match) -> str:
            anchor = m.group(1) or ""
            display = m.group(2) or ""
            if display:
                return f"[[{new_stem}{anchor}|{display}]]"
            return f"[[{new_stem}{anchor}]]"

        updated, n = pattern.subn(_replacer, updated)
        if n:
            count += n
            if not dry_run:
                p.write_text(updated)
    return count


# ═══════════════════════════════════════════════════════════════════════════
# Flatpak / URI helpers
# ═══════════════════════════════════════════════════════════════════════════

_OBSIDIAN_FLATPAK_ID = "md.obsidian.Obsidian"
_OBSIDIAN_REG = OBSIDIAN_REG  # reuse


def _flatpak_cmd() -> Optional[List[str]]:
    """Return ['flatpak', 'run', 'md.obsidian.Obsidian'] or None."""
    fp = shutil.which("flatpak")
    if not fp:
        return None
    r = subprocess.run([fp, "info", _OBSIDIAN_FLATPAK_ID], capture_output=True)
    if r.returncode != 0:
        return None
    return [fp, "run", _OBSIDIAN_FLATPAK_ID]


def _obsidian_uri(vault: Path, rel: Path) -> str:
    """Build obsidian://open URI from vault path and relative note path."""
    vault_name = vault.name
    file_part = str(rel.with_suffix(""))
    return f"obsidian://open?vault={quote(vault_name)}&file={quote(file_part)}"


def _open_in_obsidian(vault: Path, note: Path, dry_run: bool = False) -> None:
    """Open a note in Obsidian via URI scheme through flatpak."""
    rel = note.relative_to(vault)
    uri = _obsidian_uri(vault, rel)
    if dry_run:
        print(uri)
        return
    cmd = _flatpak_cmd()
    if cmd:
        subprocess.Popen(cmd + [uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(_c("opened in Obsidian:", _GREEN), str(rel))
    else:
        # fallback to xdg-open
        xdg = shutil.which("xdg-open")
        if not xdg:
            _die("cannot open: flatpak not available and xdg-open not found")
        subprocess.Popen([xdg, uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(_c("opened via xdg-open:", _GREEN), str(rel))


# ═══════════════════════════════════════════════════════════════════════════
# Commands
# ═══════════════════════════════════════════════════════════════════════════

def cmd_config(args: argparse.Namespace, cfg: dict) -> None:
    """Manage configuration."""
    if args.vault:
        cfg["vault_path"] = str(Path(args.vault).expanduser().resolve())
        _save_config(cfg)
        _ok(f"vault set to {cfg['vault_path']}")
    elif args.list:
        discovered = _discover_vaults()
        if discovered:
            print(_c("Discovered vaults:", _CYAN, _BOLD))
            for name, vpath in discovered.items():
                marker = _c(" ← default", _GREEN) if str(vpath) == cfg.get("vault_path") else ""
                print(f"  {_c(name, _GREEN)}  {vpath}{marker}")
        print()
        raw = cfg.get("vault_path") or cfg.get("vaults", {}).get("default", {}).get("path")
        if raw:
            print(f"  configured vault: {raw}")
        else:
            print(_c("  no vault configured", _DIM))
    elif args.get:
        if args.get in cfg:
            print(cfg[args.get])
        else:
            _die(f"key not found: {args.get}")
    else:
        # show all config
        for k, v in cfg.items():
            print(f"{_c(k, _YELLOW)}: {v}")


def cmd_init(args: argparse.Namespace, cfg: dict) -> None:
    """Initialise a vault skeleton."""
    target = Path(args.path).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    odir = target / ".obsidian"
    if odir.exists():
        _ok(f"already initialised: {target}")
        return
    odir.mkdir()
    # workspace
    (odir / "workspace.json").write_text(json.dumps(
        {"main": {"id": "main", "type": "split", "children": [], "direction": "vertical"},
         "left": {"id": "left", "type": "leaves", "children": [], "collapsed": True},
         "right": {"id": "right", "type": "leaves", "children": [], "collapsed": True},
         "active": "", "lastOpenFiles": []}, indent=2))
    # app.json
    (odir / "app.json").write_text(json.dumps(
        {"legacyEditor": False, "livePreview": True, "spellcheck": True}, indent=2))
    (odir / "plugins").mkdir()
    # templates dir
    (target / "Templates").mkdir(exist_ok=True)
    # daily dir
    (target / "Daily").mkdir(exist_ok=True)
    # gitignore if no git
    if not (target / ".git").exists():
        (target / ".gitignore").write_text(".obsidian/workspace.json\n.DS_Store\n")
    _ok(f"vault initialised: {target}")


def cmd_new(args: argparse.Namespace, cfg: dict) -> None:
    """Create a new note."""
    vault = _resolve_vault(cfg)
    title = args.title
    slug = _slugify(title)
    filepath = vault / f"{slug}.md"

    if filepath.exists():
        _die(f"note already exists: {filepath}")

    # resolve template
    body = ""
    if args.template:
        tdir = vault / "Templates"
        tpath = tdir / f"{args.template}.md"
        if not tpath.exists():
            # try as path
            tpath = Path(args.template).expanduser()
        if tpath.exists():
            _, _, body = _read_note(tpath)
            body = body.replace('{{title}}', title)
        else:
            _warn(f"template not found: {args.template}")

    today = date.today().isoformat()
    tags = [t.strip() for t in args.tags.split(",")] if args.tags else []
    fm = {"title": title, "created": today, "tags": tags}
    if not body:
        body = f"# {title}\n\n"
    _write_note(filepath, fm, body)
    _ok(f"created: {_c(str(filepath.relative_to(vault)), _GREEN)}")

    if args.open:
        _open_in_obsidian(vault, filepath, dry_run=args.dry_run)
    elif not args.no_edit:
        _edit_file(filepath)


def cmd_today(args: argparse.Namespace, cfg: dict) -> None:
    """Create/open today's daily note."""
    vault = _resolve_vault(cfg)
    offset = args.offset or 0
    d = date.today() + timedelta(days=offset)
    ds = d.isoformat()
    daily_dir = vault / "Daily"
    daily_dir.mkdir(exist_ok=True)
    filepath = daily_dir / f"{ds}.md"

    if not filepath.exists():
        fm = {"title": ds, "created": ds, "tags": ["daily"]}
        body = f"# {ds}\n\n## Tasks\n\n- \n\n## Notes\n\n"
        _write_note(filepath, fm, body)
        _ok(f"daily note created: {_c(ds, _GREEN)}")
    else:
        print(_c("existing daily note:", _DIM), str(filepath.relative_to(vault)))

    if args.open:
        _open_in_obsidian(vault, filepath, dry_run=args.dry_run)
    else:
        _edit_file(filepath)


def cmd_capture(args: argparse.Namespace, cfg: dict) -> None:
    """Capture stdin into the daily note or a new note."""
    vault = _resolve_vault(cfg)
    text = sys.stdin.read().strip()
    if not text:
        _die("nothing to capture (stdin was empty)")

    # Determine target: daily note or named note
    if args.title:
        slug = _slugify(args.title)
        filepath = vault / f"{slug}.md"
        if not filepath.exists():
            today = date.today().isoformat()
            fm = {"title": args.title, "created": today, "tags": ["capture"]}
            _write_note(filepath, fm, f"# {args.title}\n\n{text}\n")
            _ok(f"captured to: {_c(str(filepath.relative_to(vault)), _GREEN)}")
        else:
            # append to existing
            full, fm, body = _read_note(filepath)
            _write_note(filepath, fm, body.rstrip("\n") + f"\n\n{text}\n")
            _ok(f"appended to: {_c(str(filepath.relative_to(vault)), _GREEN)}")
    else:
        # append to today's daily note
        ds = date.today().isoformat()
        daily_dir = vault / "Daily"
        daily_dir.mkdir(exist_ok=True)
        filepath = daily_dir / f"{ds}.md"

        if not filepath.exists():
            fm = {"title": ds, "created": ds, "tags": ["daily"]}
            body = f"# {ds}\n\n## Captures\n\n{text}\n"
            _write_note(filepath, fm, body)
        else:
            full, fm, body = _read_note(filepath)
            _write_note(filepath, fm, body.rstrip("\n") + f"\n\n{text}\n")
        _ok(f"captured to daily: {_c(ds, _GREEN)}")


def cmd_open(args: argparse.Namespace, cfg: dict) -> None:
    """Open a note in Obsidian."""
    vault = _resolve_vault(cfg)
    note = _note_path(vault, args.query)
    _open_in_obsidian(vault, note, dry_run=args.dry_run)


def cmd_search(args: argparse.Namespace, cfg: dict) -> None:
    """Full-text search across the vault."""
    vault = _resolve_vault(cfg)
    query = args.query
    use_rg = bool(shutil.which("rg"))

    content_hits: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    if use_rg:
        r = subprocess.run(
            ["rg", "--line-number", "--color=never", "--smart-case",
             "--glob", "*.md", "--", query, str(vault)],
            capture_output=True, text=True)
        for line in r.stdout.strip().splitlines():
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            fpath = parts[0]
            rel = _rel(vault, Path(fpath))
            content_hits[rel].append((int(parts[1]), parts[2].strip()))
    else:
        r = subprocess.run(
            ["grep", "-rn", "--include=*.md", "-i", "--", query, str(vault)],
            capture_output=True, text=True)
        for line in r.stdout.strip().splitlines():
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            fpath = parts[0]
            rel = _rel(vault, Path(fpath))
            content_hits[rel].append((int(parts[1]), parts[2].strip()))

    # filename hits
    name_hits = sorted(
        str(p.relative_to(vault))
        for p in vault.rglob("*.md")
        if query.lower() in p.stem.lower()
    )

    # merge and rank by hit count
    all_keys = set(content_hits.keys()) | set(name_hits)
    ranked = sorted(
        all_keys,
        key=lambda k: (len(content_hits.get(k, [])), k in name_hits),
        reverse=True,
    )

    if not ranked:
        print(_c("no results", _DIM))
        return

    print(_c(f"\n  {len(ranked)} result(s) for '{query}':", _CYAN, _BOLD))
    print()
    for rel in ranked:
        hits = content_hits.get(rel, [])
        score = _c(
            f"[{len(hits)} hit{'s' if len(hits) != 1 else ''}]"
            if hits else "[name match]",
            _MAGENTA if hits else _YELLOW,
        )
        print(f"  {_c(rel, _GREEN, _BOLD)} {score}")
        for lineno, txt in hits[:5]:
            highlighted = _c(txt, _BOLD) if _NO_COLOR else _highlight(txt, query)
            print(f"    {_c(str(lineno), _DIM)}: {highlighted}")
        if len(hits) > 5:
            print(f"    {_c(f'… and {len(hits)-5} more lines', _DIM)}")
        print()


def cmd_find(args: argparse.Namespace, cfg: dict) -> None:
    """Interactive fuzzy find via fzf."""
    vault = _resolve_vault(cfg)
    fzf = shutil.which("fzf")
    if not fzf:
        _warn("fzf not found; falling back to search")
        args.query = args.query or ""
        cmd_search(args, cfg)
        return

    # Build list of notes with title + path
    notes = sorted(vault.rglob("*.md"))
    items: List[Tuple[str, Path]] = []
    for p in notes:
        _, fm, _ = _read_note(p)
        title = fm.get("title") or p.stem
        tags = fm.get("tags", [])
        if isinstance(tags, str):
            tags = [tags]
        tag_str = " #" + " #".join(str(t) for t in tags) if tags else ""
        rel = _rel(vault, p)
        items.append((f"{title}  {_c(rel, _DIM)}{tag_str}", p))

    # Filter by query if provided
    if args.query:
        q = args.query.lower()
        items = [(d, p) for d, p in items if q in p.stem.lower() or q in d.lower()]

    # Let fzf use raw strings (strip ANSI for fzf, display colored in preview)
    input_lines = [item[0] for item in items]
    preview_cmd = f"bat --color=always --style=header,grid --line-range :30 {{}} 2>/dev/null || head -30 {{}}"

    env = os.environ.copy()
    env.setdefault("FZF_DEFAULT_OPTS",
        "--reverse --cycle --no-mouse --preview-window=right:60%:wrap")
    fzf_args = [fzf, "--preview", preview_cmd, "--with-nth", "1"]

    r = subprocess.run(
        fzf_args,
        input="\n".join(input_lines),
        capture_output=True, text=True, env=env,
    )

    if r.returncode != 0:
        return  # no selection

    # The selected item is in the format "title  path"
    # We need to map back. Use the index.
    selected_line = r.stdout.strip()
    try:
        idx = input_lines.index(selected_line)
    except ValueError:
        # fzf may have stripped ANSI — try matching without
        clean = re.sub(r"\033\[[0-9;]*m", "", selected_line)
        for i, line in enumerate(input_lines):
            if re.sub(r"\033\[[0-9;]*m", "", line) == clean:
                idx = i
                break
        else:
            _die("could not resolve selection")
    selected_path = items[idx][1]

    if args.raw:
        print(selected_path)
    else:
        # show note content
        full, fm, body = _read_note(selected_path)
        print(_c("─" * 50, _DIM))
        print(_c(f"  {_rel(vault, selected_path)}", _GREEN, _BOLD))
        for k, v in fm.items():
            print(f"  {_c(k, _YELLOW)}: {v}")
        print(_c("─" * 50, _DIM))
        print(body.rstrip())


def cmd_list(args: argparse.Namespace, cfg: dict) -> None:
    """List notes with optional tag filter."""
    vault = _resolve_vault(cfg)
    tag_filter = args.tag

    notes = sorted(vault.rglob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)

    matched: List[Tuple[Path, dict]] = []
    for note in notes:
        _, fm, _ = _read_note(note)
        if tag_filter:
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            if tag_filter not in tags:
                continue
        matched.append((note, fm))

    if tag_filter and not matched:
        print(_c(f"no notes with tag '{tag_filter}'", _DIM))
        return

    print(_c(f"Notes ({len(matched)}):", _CYAN, _BOLD))
    print()
    for note, fm in matched:
        rel = _rel(vault, note)
        title = fm.get("title") or note.stem
        created = fm.get("created", "")
        tags = fm.get("tags", [])
        tag_str = (
            "  " + " ".join(_c(f"#{t}", _MAGENTA) for t in tags)
            if isinstance(tags, list) and tags
            else ""
        )
        date_str = _c(f"  ({created})", _DIM) if created else ""
        print(f"  {_c(rel, _GREEN)}{date_str}")
        print(f"    {_c(title, _BOLD)}{tag_str}")
    print()


def cmd_rename(args: argparse.Namespace, cfg: dict) -> None:
    """Rename a note and update all [[wiki-links]] across the vault."""
    vault = _resolve_vault(cfg)
    old_query = args.old
    new_title = args.new
    new_slug = _slugify(new_title)

    old_path = _note_path(vault, old_query)
    old_slug = old_path.stem
    new_path = old_path.with_stem(new_slug)

    if new_path.exists() and old_path != new_path:
        _die(f"target already exists: {_rel(vault, new_path)}")

    # Read existing content
    full, fm, body = _read_note(old_path)
    fm["title"] = new_title
    fm["modified"] = date.today().isoformat()

    # Write new file
    _write_note(new_path, fm, body)

    # Remove old file
    if old_path != new_path:
        old_path.unlink()

    # Update wiki-links across vault
    fixed = 0
    if not args.no_fix:
        fixed = _rename_wikilinks(vault, old_slug, new_slug, dry_run=args.dry_run)

    _ok(f"renamed: {_c(_rel(vault, new_path), _GREEN)}")
    if fixed:
        print(_c(f"  updated {fixed} wiki-link(s) across vault", _DIM))


def cmd_frontmatter(args: argparse.Namespace, cfg: dict) -> None:
    """Get or set frontmatter fields."""
    vault = _resolve_vault(cfg)

    if args.action == "get":
        if args.field == "--all" or not args.field:
            # dump all frontmatter
            note = _note_path(vault, args.note)
            _, fm, _ = _read_note(note)
            if args.json:
                print(json.dumps(fm, indent=2))
            else:
                for k, v in fm.items():
                    print(f"{_c(k, _YELLOW)}: {v}")
        else:
            note = _note_path(vault, args.note)
            _, fm, _ = _read_note(note)
            val = fm.get(args.field, "")
            if isinstance(val, list):
                val = ", ".join(val)
            print(val)

    elif args.action == "set":
        if not args.note:
            _die("usage: obs frontmatter set <field> <value> --note <note>")
        note = _note_path(vault, args.note)
        full, fm, body = _read_note(note)
        value: Any = args.value
        # detect list
        if value.startswith("[") and value.endswith("]"):
            value = [x.strip().strip("'\"") for x in value[1:-1].split(",") if x.strip()]
        fm[args.field] = value
        fm.setdefault("modified", date.today().isoformat())
        _write_note(note, fm, body)
        _ok(f"set {_c(args.field, _YELLOW)} = {value} on {_c(_rel(vault, note), _GREEN)}")

    elif args.action == "batch":
        """Batch frontmatter update: set <field> <value> --where <expr>"""
        expr = args.where or ""
        updated = 0
        for p in vault.rglob("*.md"):
            full, fm, body = _read_note(p)
            if expr and not _match_query(p, fm, expr.split()):
                continue
            val: Any = args.value
            if val.startswith("[") and val.endswith("]"):
                val = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            fm[args.field] = val
            fm.setdefault("modified", date.today().isoformat())
            _write_note(p, fm, body)
            updated += 1
        _ok(f"updated frontmatter on {updated} note(s)")


def cmd_orphans(args: argparse.Namespace, cfg: dict) -> None:
    """List notes that no other note links to."""
    vault = _resolve_vault(cfg)
    notes = sorted(vault.rglob("*.md"))
    # Build link graph
    linked_to: Dict[str, int] = defaultdict(int)
    for p in notes:
        text = p.read_text(errors="replace")
        for target in _extract_wikilinks(text):
            linked_to[_slugify(target)] += 1

    orphans: List[Path] = []
    for p in notes:
        slug = p.stem
        # skip daily notes and templates
        if p.parent.name in ("Daily", "Templates", ".obsidian"):
            continue
        if slug not in linked_to:
            # Check if it links to anything itself
            text = p.read_text(errors="replace")
            out_links = _extract_wikilinks(text)
            orphans.append(p)

    if not orphans:
        print(_c("no orphan notes", _GREEN))
        return

    print(_c(f"{len(orphans)} orphan note(s):", _CYAN, _BOLD))
    print()
    for p in orphans:
        text = p.read_text(errors="replace")
        out = _extract_wikilinks(text)
        rel = _rel(vault, p)
        link_info = f"  ({len(out)} outgoing link(s))" if out else _c("  (no links)", _DIM)
        print(f"  {_c(rel, _GREEN)} {link_info}")
    print()


def cmd_links(args: argparse.Namespace, cfg: dict) -> None:
    """Show incoming and outgoing wiki-links for a note."""
    vault = _resolve_vault(cfg)
    note = _note_path(vault, args.query)
    slug = note.stem

    # Outgoing
    text = note.read_text(errors="replace")
    out_links = _extract_wikilinks(text)

    # Incoming — scan all notes for links to this slug
    in_links: List[Path] = []
    for p in vault.rglob("*.md"):
        if p == note:
            continue
        pt = p.read_text(errors="replace")
        for target in _extract_wikilinks(pt):
            if _slugify(target) == slug:
                in_links.append(p)
                break

    rel = _rel(vault, note)
    print(_c(f"Links for: {rel}", _CYAN, _BOLD))
    print()

    if in_links:
        print(_c(f"Incoming ({len(in_links)}):", _YELLOW))
        for p in in_links:
            print(f"  {_c(_rel(vault, p), _GREEN)}")
    else:
        print(_c("Incoming: none", _DIM))
    print()

    if out_links:
        print(_c(f"Outgoing ({len(out_links)}):", _YELLOW))
        for target in out_links:
            # resolve target to file
            tp = _find_note(vault, target)
            display = _c(_rel(vault, tp), _GREEN) if tp else _c(target, _RED)
            print(f"  {display}")
    else:
        print(_c("Outgoing: none", _DIM))
    print()


def cmd_doctor(args: argparse.Namespace, cfg: dict) -> None:
    """Check vault health: broken links, missing frontmatter, stale notes."""
    vault = _resolve_vault(cfg)
    issues = 0
    notes = sorted(vault.rglob("*.md"))

    print(_c("Doctor: checking vault health…", _CYAN, _BOLD))
    print()

    # 1. Broken wiki-links
    broken: List[Tuple[Path, str]] = []
    for p in notes:
        text = p.read_text(errors="replace")
        for target in _extract_wikilinks(text):
            if not _find_note(vault, target):
                # might be a heading anchor [[Note#Heading]] — check if note exists
                base = target.split("#")[0]
                if base and not _find_note(vault, base):
                    broken.append((p, target))
    if broken:
        print(_c(f"  ⚠ {len(broken)} broken wiki-link(s)", _YELLOW, _BOLD))
        for p, target in broken[:10]:
            print(f"    {_c(_rel(vault, p), _GREEN)} → {_c(target, _RED)}")
        if len(broken) > 10:
            print(f"    … and {len(broken) - 10} more")
        issues += len(broken)
    else:
        print(_c("  ✓ wiki-links: all valid", _GREEN))
    print()

    # 2. Missing frontmatter
    no_fm = [p for p in notes if not _FM_RE.match(p.read_text(errors="replace"))]
    if no_fm:
        print(_c(f"  ⚠ {len(no_fm)} note(s) without frontmatter", _YELLOW, _BOLD))
        for p in no_fm[:5]:
            print(f"    {_c(_rel(vault, p), _GREEN)}")
        if len(no_fm) > 5:
            print(f"    … and {len(no_fm) - 5} more")
        issues += len(no_fm)
    else:
        print(_c("  ✓ frontmatter: all notes have frontmatter", _GREEN))
    print()

    # 3. Stale notes (no modified field, created > 90 days)
    stale = 0
    cutoff = date.today() - timedelta(days=90)
    for p in notes:
        _, fm, _ = _read_note(p)
        created = fm.get("created")
        if created and not fm.get("modified"):
            try:
                cd = date.fromisoformat(str(created))
                if cd < cutoff:
                    stale += 1
            except (ValueError, TypeError):
                pass
    if stale:
        print(_c(f"  ⚠ {stale} note(s) >90 days old with no 'modified' field", _YELLOW, _BOLD))
        issues += stale
    else:
        print(_c("  ✓ staleness: all recent or modified", _GREEN))
    print()

    # 4. Orphan count
    all_slugs = {p.stem for p in notes}
    linked_slugs: set[str] = set()
    for p in notes:
        text = p.read_text(errors="replace")
        for target in _extract_wikilinks(text):
            linked_slugs.add(_slugify(target))
    orphan_count = len(all_slugs - linked_slugs)
    print(_c(f"  ℹ {orphan_count} orphan note(s) (run 'obs orphans')", _CYAN if orphan_count else _GREEN))

    if issues == 0:
        print(_c("  ✓ vault is healthy!", _GREEN, _BOLD))
    else:
        print(_c(f"\n  {issues} issue(s) found", _YELLOW))


def cmd_tags(args: argparse.Namespace, cfg: dict) -> None:
    """List, rename, or merge tags across the vault."""
    vault = _resolve_vault(cfg)

    if args.action == "list":
        tag_count: Dict[str, int] = defaultdict(int)
        for p in vault.rglob("*.md"):
            _, fm, _ = _read_note(p)
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            if isinstance(tags, list):
                for tag in tags:
                    tag_count[str(tag)] += 1
        if not tag_count:
            print(_c("no tags found", _DIM))
            return
        sorted_tags = sorted(tag_count.items(), key=lambda x: -x[1])
        print(_c(f"Tags ({len(sorted_tags)}):", _CYAN, _BOLD))
        for tag, count in sorted_tags:
            print(f"  {_c('#' + tag, _MAGENTA)}  {_c(str(count), _DIM)}")
        print()

    elif args.action == "rename":
        old_tag = args.old_tag
        new_tag = args.new_tag
        updated = 0
        for p in vault.rglob("*.md"):
            full, fm, body = _read_note(p)
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            if isinstance(tags, list) and old_tag in tags:
                tags = [new_tag if t == old_tag else t for t in tags]
                fm["tags"] = tags
                fm.setdefault("modified", date.today().isoformat())
                _write_note(p, fm, body)
                updated += 1
        _ok(f"renamed tag #{old_tag} → #{new_tag} on {updated} note(s)")

    elif args.action == "merge":
        source = args.source_tag
        target = args.target_tag
        updated = 0
        for p in vault.rglob("*.md"):
            full, fm, body = _read_note(p)
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            if isinstance(tags, list) and source in tags:
                tags = [t for t in tags if t != source]
                if target not in tags:
                    tags.append(target)
                fm["tags"] = tags
                fm.setdefault("modified", date.today().isoformat())
                _write_note(p, fm, body)
                updated += 1
        _ok(f"merged #{source} → #{target} on {updated} note(s)")


def cmd_git(args: argparse.Namespace, cfg: dict) -> None:
    """Git operations on the vault."""
    vault = _resolve_vault(cfg)
    git = shutil.which("git")
    if not git:
        _die("git not found on PATH")

    if not (vault / ".git").exists():
        _die(f"not a git repository: {vault}")

    if args.action == "status":
        r = subprocess.run([git, "-C", str(vault), "status", "--short"],
                          capture_output=True, text=True)
        output = r.stdout.strip() or _c("clean", _GREEN)
        print(output)

    elif args.action == "log":
        r = subprocess.run(
            [git, "-C", str(vault), "log", "--oneline", "--graph",
             f"-n{args.n or 20}", "--", "*.md"],
            capture_output=True, text=True)
        output = r.stdout.strip() or _c("no history", _DIM)
        print(output)

    elif args.action == "commit":
        if args.auto:
            r = subprocess.run(
                [git, "-C", str(vault), "add", "-A"],
                capture_output=True, text=True)
            r = subprocess.run(
                [git, "-C", str(vault), "diff", "--cached", "--quiet"],
                capture_output=True)
            if r.returncode == 0:
                print(_c("nothing to commit", _DIM))
                return
            r = subprocess.run(
                [git, "-C", str(vault), "commit", "-m", args.message or "obs: auto-commit"],
                capture_output=True, text=True)
            print(r.stdout.strip())
        else:
            # interactive commit
            r = subprocess.run(
                [git, "-C", str(vault), "add", "-A"],
                capture_output=True, text=True)
            r = subprocess.run(
                [git, "-C", str(vault), "diff", "--cached", "--quiet"],
                capture_output=True)
            if r.returncode == 0:
                print(_c("nothing to commit", _DIM))
                return
            r = subprocess.run(
                [git, "-C", str(vault), "commit"],
                capture_output=False)  # interactive

    elif args.action == "diff":
        if args.note:
            note = _note_path(vault, args.note)
            r = subprocess.run(
                [git, "-C", str(vault), "diff", "--", str(note)],
                capture_output=True, text=True)
            print(r.stdout.strip() or _c("no changes", _DIM))
        else:
            r = subprocess.run(
                [git, "-C", str(vault), "diff", "--", "*.md"],
                capture_output=True, text=True)
            print(r.stdout.strip() or _c("no changes", _DIM))


# ═══════════════════════════════════════════════════════════════════════════
# Shell completions
# ═══════════════════════════════════════════════════════════════════════════

_COMPLETIONS_BASH = """_obs_completions() {
    local cur prev words cword
    _init_completion || return

    local commands="init config vault new today capture open find search query rename frontmatter orphans links doctor tags git completions"

    if [[ $cword -eq 1 ]]; then
        COMPREPLY=($(compgen -W "$commands" -- "$cur"))
        return
    fi

    local prev_cmd="${words[1]}"
    case "$prev_cmd" in
        config)    COMPREPLY=($(compgen -W "--vault --list --get" -- "$cur")) ;;
        new)       COMPREPLY=($(compgen -W "--template --tags --open --no-edit --dry-run" -- "$cur")) ;;
        open|find|search|links)
                   COMPREPLY=($(compgen -W "--dry-run" -- "$cur")) ;;
        rename)    COMPREPLY=($(compgen -W "--no-fix --dry-run" -- "$cur")) ;;
        tags)      COMPREPLY=($(compgen -W "list rename merge" -- "$cur")) ;;
        frontmatter)
                   COMPREPLY=($(compgen -W "get set batch" -- "$cur")) ;;
        git)       COMPREPLY=($(compgen -W "status log commit diff" -- "$cur")) ;;
    esac
}
complete -F _obs_completions obs"""

_COMPLETIONS_ZSH = """#compdef obs
_obs() {
    local -a commands
    commands=(
        'init:initialise a vault'
        'config:manage configuration'
        'vault:show vault stats'
        'new:create a new note'
        'today:open daily note'
        'capture:capture stdin to a note'
        'open:open note in Obsidian'
        'find:interactive fuzzy find'
        'search:full-text search'
        'rename:rename a note with link fixing'
        'frontmatter:get/set frontmatter fields'
        'orphans:find unlinked notes'
        'links:show note links'
        'doctor:vault health check'
        'tags:manage tags'
        'git:vault git operations'
        'completions:generate shell completions'
    )
    _describe 'obs' commands
}
compdef _obs obs"""


def cmd_completions(args: argparse.Namespace, cfg: dict) -> None:
    """Generate shell completion script."""
    shell = args.shell or "bash"
    if shell == "bash":
        print(_COMPLETIONS_BASH)
    elif shell == "zsh":
        print(_COMPLETIONS_ZSH)
    else:
        _die(f"unsupported shell: {shell} (use bash or zsh)")


# ═══════════════════════════════════════════════════════════════════════════
# Utilities
# ═══════════════════════════════════════════════════════════════════════════

def _rel(vault: Path, path: Path) -> str:
    """Return relative path for display."""
    try:
        return str(path.relative_to(vault))
    except ValueError:
        return str(path)


def _match_query(path: Path, fm: dict, expr_parts: List[str]) -> bool:
    """Simple query expression matcher for --where filters.
    Supports: tag:#foo, created:>90d, modified:>7d
    """
    for part in expr_parts:
        if ":" not in part:
            continue
        key, _, val = part.partition(":")
        if key == "tag" and val.startswith("#"):
            tags = fm.get("tags", [])
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",")]
            if val[1:] not in tags:
                return False
        elif key == "created" and val.startswith(">"):
            try:
                days = int(val[1:].rstrip("d"))
                cd = fm.get("created")
                if cd:
                    cd_date = date.fromisoformat(str(cd))
                    if cd_date > date.today() - timedelta(days=days):
                        return False
            except (ValueError, TypeError):
                pass
        elif key == "modified" and val.startswith(">"):
            try:
                days = int(val[1:].rstrip("d"))
                md = fm.get("modified")
                if md:
                    md_date = date.fromisoformat(str(md))
                    if md_date > date.today() - timedelta(days=days):
                        return False
            except (ValueError, TypeError):
                pass
    return True


def _edit_file(path: Path) -> None:
    """Open a file in the user's editor."""
    editor = (
        os.environ.get("EDITOR")
        or shutil.which("vim")
        or shutil.which("nano")
        or shutil.which("vi")
    )
    if not editor:
        print(_c("no editor found; set $EDITOR", _DIM))
        return
    try:
        subprocess.run([editor, str(path)], check=False)
    except FileNotFoundError:
        _warn(f"editor not found: {editor}")


def _highlight(text: str, query: str) -> str:
    """Bold-highlight query occurrences (case-insensitive)."""
    if _NO_COLOR:
        return text
    pat = re.compile(re.escape(query), re.IGNORECASE)
    return pat.sub(lambda m: _BOLD + _YELLOW + m.group() + _RESET, text)


# ═══════════════════════════════════════════════════════════════════════════
# CLI wiring
# ═══════════════════════════════════════════════════════════════════════════

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="obs",
        description=_c("Obsidian CLI — manage your vault from the terminal", _CYAN, _BOLD),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            {c}examples:{r}
              {g}obs new "Meeting Notes"{r}
              {g}obs today --open{r}
              {g}echo "quick idea" | obs capture{r}
              {g}obs find "system design"{r}
              {g}obs rename "old title" "new title"{r}
              {g}obs frontmatter set status archived --where "tag:#project AND modified:>90d"{r}
              {g}obs doctor{r}
              {g}obs completions bash > /etc/bash_completion.d/obs{r}
        """.format(
            c="",
            r=_RESET if not _NO_COLOR else "",
            g="" if _NO_COLOR else _GREEN,
        )),
    )
    sub = p.add_subparsers(dest="command", metavar="<command>", required=True)

    # init
    pi = sub.add_parser("init", help="initialise a vault skeleton")
    pi.add_argument("path", help="vault directory path")
    pi.set_defaults(fn=cmd_init)

    # config
    pc = sub.add_parser("config", help="manage configuration")
    pc.add_argument("--vault", metavar="PATH", help="set vault path")
    pc.add_argument("--list", action="store_true", help="list discovered vaults")
    pc.add_argument("--get", metavar="KEY", help="get a config value")
    pc.set_defaults(fn=cmd_config)

    # vault
    pv = sub.add_parser("vault", help="show vault stats")
    pv.set_defaults(fn=cmd_vault)

    # new
    pn = sub.add_parser("new", help="create a new note")
    pn.add_argument("title", help="note title")
    pn.add_argument("--template", "-t", metavar="T", help="template name or path")
    pn.add_argument("--tags", metavar="TAGS", help="comma-separated tags")
    pn.add_argument("--open", "-o", action="store_true", help="open in Obsidian after creation")
    pn.add_argument("--no-edit", action="store_true", help="don't open editor")
    pn.add_argument("--dry-run", action="store_true", help="show URI without opening")
    pn.set_defaults(fn=cmd_new)

    # today
    pd = sub.add_parser("today", help="create/open today's daily note")
    pd.add_argument("--offset", "-o", type=int, default=0, help="day offset (e.g. -1 for yesterday)")
    pd.add_argument("--open", action="store_true", help="open in Obsidian")
    pd.set_defaults(fn=cmd_today)

    # capture
    pc2 = sub.add_parser("capture", help="capture stdin to daily note or named note")
    pc2.add_argument("--title", "-t", metavar="TITLE", help="capture to a named note instead of daily")
    pc2.set_defaults(fn=cmd_capture)

    # open
    po = sub.add_parser("open", help="open a note in Obsidian")
    po.add_argument("query", help="note title or slug")
    po.add_argument("--dry-run", action="store_true", help="show URI without opening")
    po.set_defaults(fn=cmd_open)

    # search
    ps = sub.add_parser("search", help="full-text search")
    ps.add_argument("query", help="search query")
    ps.set_defaults(fn=cmd_search)

    # find
    pf = sub.add_parser("find", help="interactive fuzzy find (fzf)")
    pf.add_argument("query", nargs="?", help="optional pre-filter")
    pf.add_argument("--raw", action="store_true", help="just output paths")
    pf.set_defaults(fn=cmd_find)

    # list
    plist = sub.add_parser("list", help="list notes")
    plist.add_argument("--tag", metavar="TAG", help="filter by tag")
    plist.set_defaults(fn=cmd_list)

    # rename
    pr = sub.add_parser("rename", help="rename a note and fix wiki-links")
    pr.add_argument("old", help="current note title or slug")
    pr.add_argument("new", help="new title")
    pr.add_argument("--no-fix", action="store_true", help="skip updating wiki-links")
    pr.add_argument("--dry-run", action="store_true", help="show what would be updated")
    pr.set_defaults(fn=cmd_rename)

    # frontmatter
    pfm = sub.add_parser("frontmatter", help="get/set frontmatter fields")
    pfm.add_argument("action", choices=["get", "set", "batch"], help="action")
    pfm.add_argument("field", nargs="?", help="field name")
    pfm.add_argument("value", nargs="?", help="field value (for set/batch)")
    pfm.add_argument("--note", metavar="NOTE", help="note title/slug (for get/set)")
    pfm.add_argument("--where", metavar="EXPR", help="filter expression (for batch)")
    pfm.add_argument("--json", action="store_true", help="JSON output")
    pfm.set_defaults(fn=cmd_frontmatter)

    # orphans
    sub.add_parser("orphans", help="list notes with no incoming links").set_defaults(fn=cmd_orphans)

    # links
    pli = sub.add_parser("links", help="show incoming/outgoing links for a note")
    pli.add_argument("query", help="note title or slug")
    pli.set_defaults(fn=cmd_links)

    # doctor
    sub.add_parser("doctor", help="check vault health").set_defaults(fn=cmd_doctor)

    # tags
    ptg = sub.add_parser("tags", help="manage tags")
    ptg.add_argument("action", choices=["list", "rename", "merge"], help="tag action")
    ptg.add_argument("old_tag", nargs="?", help="tag to rename")
    ptg.add_argument("new_tag", nargs="?", help="new tag name")
    ptg.add_argument("source_tag", nargs="?", help="tag to merge from (for merge)")
    ptg.add_argument("target_tag", nargs="?", help="tag to merge into (for merge)")
    ptg.set_defaults(fn=cmd_tags)

    # git
    pg = sub.add_parser("git", help="vault git operations")
    pg.add_argument("action", choices=["status", "log", "commit", "diff"], help="git action")
    pg.add_argument("--n", type=int, default=20, help="number of log entries")
    pg.add_argument("--message", "-m", metavar="MSG", help="commit message (for auto-commit)")
    pg.add_argument("--auto", action="store_true", help="auto stage and commit")
    pg.add_argument("--note", metavar="NOTE", help="note slug for per-file diff")
    pg.set_defaults(fn=cmd_git)

    # completions
    pcomp = sub.add_parser("completions", help="generate shell completion script")
    pcomp.add_argument("shell", nargs="?", choices=["bash", "zsh"], default="bash", help="shell type")
    pcomp.set_defaults(fn=cmd_completions)

    return p


def cmd_vault(args: argparse.Namespace, cfg: dict) -> None:
    """Show vault stats."""
    vault = _resolve_vault(cfg)
    notes = list(vault.rglob("*.md"))
    note_count = len(notes)

    last_mod: float = 0.0
    last_file: Optional[Path] = None
    for n in notes:
        mt = n.stat().st_mtime
        if mt > last_mod:
            last_mod = mt
            last_file = n

    last_str = datetime.fromtimestamp(last_mod).strftime("%Y-%m-%d %H:%M") if last_mod else "—"
    last_rel = str(last_file.relative_to(vault)) if last_file else "—"

    # Count linked vs orphan
    all_slugs = {p.stem for p in notes}
    linked_slugs: set[str] = set()
    for p in notes:
        text = p.read_text(errors="replace")
        for target in _extract_wikilinks(text):
            linked_slugs.add(_slugify(target))
    orphan_count = len(all_slugs - linked_slugs)

    # Tag stats
    tag_count: dict[str, int] = defaultdict(int)
    for p in notes:
        _, fm, _ = _read_note(p)
        tags = fm.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        for tag in tags:
            tag_count[str(tag)] += 1
    top_tags = sorted(tag_count.items(), key=lambda x: -x[1])[:5]

    print(_c("Vault", _CYAN, _BOLD))
    print(f"  {_c('path:', _YELLOW)}        {vault}")
    print(f"  {_c('notes:', _YELLOW)}       {note_count}")
    if orphan_count:
        print(f"  {_c('orphans:', _RED)}      {orphan_count}")
    print(f"  {_c('last modified:', _YELLOW)}  {_c(last_str, _DIM)}  {last_rel}")
    if top_tags:
        tags_display = "  ".join(f"{_c('#' + t, _MAGENTA)} ({c})" for t, c in top_tags)
        print(f"  {_c('top tags:', _YELLOW)}    {tags_display}")


def main() -> None:
    p = _build_parser()
    args = p.parse_args()

    cfg = _load_config()

    # Special commands that don't need vault resolve
    standalone = {"init", "config", "completions"}
    if args.command in standalone:
        args.fn(args, cfg)
        return

    args.fn(args, cfg)


if __name__ == "__main__":
    main()
