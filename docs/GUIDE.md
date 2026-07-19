# Guide

> A comprehensive walkthrough of `obs` — from first setup to advanced workflows.

---

## Table of Contents

1. [Setup](#1-setup)
2. [Capture Workflow](#2-capture-workflow)
3. [Daily Notes](#3-daily-notes)
4. [Search & Discovery](#4-search--discovery)
5. [Frontmatter Operations](#5-frontmatter-operations)
6. [Wiki-Link Management](#6-wiki-link-management)
7. [Vault Health](#7-vault-health)
8. [Git Integration](#8-git-integration)
9. [Advanced Workflows](#9-advanced-workflows)
10. [MCP Server](#10-mcp-server)
11. [Command Reference](#command-reference)

---

## 1. Setup

### First run

```bash
obs vault
```

If you've opened Obsidian before, `obs` will find your vault automatically by reading Obsidian's registry. If it finds exactly one vault, it uses it immediately.

### Manual configuration

```bash
# Set your vault explicitly
obs config --vault ~/Documents/Obsidian\ Vault

# List all discovered vaults
obs config --list
```

### Init a new vault

```bash
obs init ~/Projects/new-vault
cd ~/Projects/new-vault && git init
```

This creates:

- `.obsidian/workspace.json` — minimal workspace file
- `.obsidian/app.json` — live preview enabled
- `Daily/` — for daily notes
- `Templates/` — for note templates
- `.gitignore` — ignores workspace state

---

## 2. Capture Workflow

The capture workflow is `obs`'s killer feature. It's designed for one thing: getting a thought into your vault in under 2 seconds.

### Quick capture to daily note

```bash
echo "book recommendation: The Pragmatic Programmer" | obs capture
```

This appends to today's `Daily/2026-06-28.md`, creating it if it doesn't exist. The pipeline is:

1. Read stdin
2. Check if daily note exists — if not, create with frontmatter
3. Append content with a blank line separator
4. Print confirmation

### Capture to a named note

```bash
curl -s https://example.com/api/summary | obs capture --title "API Research"
```

Creates or appends to `API-Research.md`.

### From anywhere

```bash
# From a pipe
grep "TODO" src/*.py | obs capture --title "Code TODOs"

# From a heredoc
cat <<EOF | obs capture
Meeting notes:
- Decision: use PostgreSQL
- Action: update schema docs
EOF

# From a file
obs capture < ~/scratch/ideas.md --title "Scratch Ideas"
```

### The capture mindset

If you use one feature, use this one. The difference between "I'll write that down later" and actually having it in your vault is speed. `obs capture` removes the friction of opening a GUI, waiting for sync, finding the right folder, naming the file, and formatting the frontmatter.

---

## 3. Daily Notes

### Today's note

```bash
obs today
```

Creates `Daily/YYYY-MM-DD.md` with frontmatter and a basic template (Tasks, Notes sections). Opens in `$EDITOR`.

### Yesterday or tomorrow

```bash
obs today --offset -1   # yesterday
obs today --offset 1    # tomorrow
```

### Open directly in Obsidian

```bash
obs today --open
```

### Daily note structure

```
---
created: 2026-06-28
tags:
  - daily
title: 2026-06-28
---

# 2026-06-28

## Tasks

- 

## Notes

```

---

## 4. Search & Discovery

### Full-text search

```bash
obs search "database connection"
```

Results are ranked by hit count and displayed with context lines. Uses `ripgrep` when available for 10-100x faster searching.

### Interactive fzf find

```bash
obs find
```

Opens `fzf` with a live preview panel showing the selected note's content with syntax highlighting (requires `bat` in the preview).

```bash
obs find "API"       # pre-filtered
obs find --raw       # output paths only (pipeable)
```

### Filter by tag

```bash
obs list --tag project
obs list --tag daily
```

---

## 5. Frontmatter Operations

### Read frontmatter

```bash
# Single field
obs frontmatter get title --note "My Note"

# All fields
obs frontmatter get --all --note "My Note" --json
```

### Write frontmatter

```bash
obs frontmatter set status published --note "My Note"
```

### Batch operations

The `--where` filter lets you target notes by tag, creation date, or modification date:

```bash
# Archive old project notes
obs frontmatter set status archived --where "tag:#project AND modified:>90d"

# Tag migration
obs frontmatter set tags "[published]" --where "tag:#draft"
```

**Where expression syntax:**

| Expression | Meaning |
|-----------|---------|
| `tag:#project` | Notes tagged `#project` |
| `modified:>30d` | Not modified in 30+ days |
| `created:>90d` | Created 90+ days ago |
| `tag:#project AND modified:>90d` | Combined conditions |

---

## 6. Wiki-Link Management

### Rename a note

```bash
obs rename "Old Project Name" "New Project Name"
```

This:

1. Renames the file on disk
2. Updates the `title` field in frontmatter
3. Scans **every file in the vault** for `[[Old Project Name]]` and replaces with `[[New Project Name]]`
4. Respects display text: `[[Old|display]]` → `[[New|display]]`
5. Preserves heading anchors: `[[Old#Section]]` → `[[New#Section]]`

### Preview rename without applying

```bash
obs rename "Old" "New" --dry-run
```

### Skip link fixing

```bash
obs rename "Old" "New" --no-fix
```

### Check links

```bash
# Show all links for a note
obs links "My Note"

# Find unlinked notes
obs orphans
```

---

## 7. Vault Health

```bash
obs doctor
```

Checks:

- **Broken wiki-links** — `[[Note]]` references where `Note.md` doesn't exist
- **Missing frontmatter** — files without a YAML block
- **Stale notes** — no `modified` field and older than 90 days
- **Orphan count** — notes with no incoming links

---

## 8. Git Integration

### Status

```bash
obs git status
```

### Quick commit

```bash
obs git commit --auto
```

Shortcut for `git add -A && git commit -m "obs: auto-commit"`.

### Custom commit

```bash
obs git commit -m "updated API docs"
```

Opens interactive commit if `--auto` and `-m` are both omitted.

### History

```bash
obs git log           # last 20 commits touching .md files
obs git log --n 5     # last 5
```

### Diff

```bash
obs git diff                   # unstaged changes
obs git diff --note "My Note"  # changes to a specific note
```

---

## 9. Advanced Workflows

### Pipeline: find → open

```bash
obs find "system design" --raw | head -3 | while read path; do
  obs open "$path"
done
```

### Pipeline: search → capture to named note

```bash
obs search "TODO" | obs capture --title "All TODOs"
```

### Daily review

```bash
#!/bin/bash
# ~/bin/daily-review.sh
echo "## Daily Review $(date +%Y-%m-%d)" | obs capture
obs find --raw -- "overdue" | while read note; do
  echo "- [ ] Review: $note" | obs capture
done
```

### Cron: auto-commit vault

```bash
# crontab -e
0 22 * * * cd ~/Documents/Obsidian\ Vault && obs git commit --auto
```

### Alias for ultra-fast capture

```bash
# ~/.bashrc
alias c="echo \$* | obs capture"
alias cn="echo \$* | obs capture --title"
```

Then: `c "thought while coding"` or `cn "Book Notes" "chapter 3 summary"`

---

## 10. MCP Server

`obs` can be driven by an AI agent through the **Model Context Protocol**
instead of shell text. The agent gets typed, structured calls — no scraping
terminal output. It needs **no Obsidian app or Local REST API plugin** (every
other Obsidian MCP server needs one or both), because it reuses the exact same
file-level primitives as the CLI.

### Run it

```bash
# Default: stdio transport — spawn as a subprocess by your agent
obs serve

# Remote: streamable HTTP or SSE (e.g. for a shared agent gateway)
obs serve --transport streamable-http --host 127.0.0.1 --port 8000
```

Register with Claude Code / Claude Desktop:

```bash
claude mcp add obs-vault -- obs-mcp
```

### The three MCP primitives

- **Tools** (12, structured JSON) — high-level operations:
  `list_notes`, `get_note` (section / block / frontmatter addressing +
  document-map), `search_notes`, `write_note`, `patch_note`,
  `manage_frontmatter`, `manage_tags`, `get_links`, `list_orphans`,
  `delete_note`, `rename_note`, `doctor`.
- **Resources** — the vault as addressable content, read by URI instead of a
  tool call: `obs://note/{path}`, `obs://daily/{date}`, `obs://tag/{tag}`.
- **Prompts** — encoded workflows the server hands to a connecting client:
  `daily_review`, `link_note`.

### Safety contract

Mutating tools are gated so an agent can plan before it writes:

- `delete_note` requires `confirm=true` (no TTY to prompt in an MCP session).
- `rename_note` / `delete_note` accept `dry_run=true` to **preview** the change
  — the backlinks that would break and the files that would move — without
  touching anything.
- The server ships an `instructions` string describing this contract, so any
  client learns the rules on connect, without external docs.

### Example agent flow

```
# Preview what a rename would touch
rename_note(old_title="Roadmap", new_title="2026 Roadmap", dry_run=true)
# -> {"dry_run": true, "new_path": "2026 Roadmap.md",
#     "would_update_backlinks": ["Q3 Planning.md", "Index.md"]}

# Apply once the plan looks right
rename_note(old_title="Roadmap", new_title="2026 Roadmap")

# Verify nothing broke
doctor()
```

### Installation

The MCP server is an optional extra:

```bash
pipx install "obs-cli[mcp]"      # then: obs serve  /  obs-mcp
# or, from source
pip install -e ".[mcp]"
```

---

## Command Reference

Every `obs` subcommand, code-verified. Positional verbs in `frontmatter`,
`git`, and `tags` are dispatched inside the command (not argparse
subcommands); they're listed as `verb` below.

### Notes & capture

| Command | Purpose | Key flags / verbs |
|---------|---------|-------------------|
| `obs new <title>` | Create a note | `--tags a,b`, `--template <name>`, `--open` (`-o`), `--no-edit`, `--dry-run` |
| `obs today` | Create/open today's daily note | `--offset N` (±days), `--open` (`-o`) |
| `obs capture` | Stdin → daily note (or `--title <name>`) | `--title` (`-t`) |
| `obs open <title>` | Open a note in Obsidian (flatpak/URI) | `--dry-run` (print URI, don't launch) |
| `obs delete <note>` | Permanently delete a note | `--yes` (`-y`) (skips the TTY prompt) |

### Search & discovery

| Command | Purpose | Key flags / verbs |
|---------|---------|-------------------|
| `obs search <query>` | Full-text search (ripgrep/grep + name match) | `--limit N`, `--cursor <c>` (pagination) |
| `obs find [query]` | Interactive `fzf` picker | `--raw` (paths only, pipeable) |
| `obs list` | List notes, newest first | `--tag <t>`, `--where <expr>`, `--limit N`, `--cursor <c>` |
| `obs links <note>` | Incoming + outgoing wiki-links | — |
| `obs orphans` | Notes with no incoming links | — |
| `obs map <note>` | Document map: headings, `^block-id`s, frontmatter keys | `--json` |

### Structure & frontmatter

| Command | Purpose | Key flags / verbs |
|---------|---------|-------------------|
| `obs section <note>` | Read one section | `--heading <h>` (nested `Parent::Child`), `--block <id>`, `--frontmatter <key>` |
| `obs patch <note> <op>` | Append/prepend/replace a section | `<op>` ∈ `append`/`prepend`/`replace`; `--heading`, `--block`, `--frontmatter`, `--create-if-missing` |
| `obs frontmatter <verb>` | Frontmatter ops | `<verb>` ∈ `get`/`set`/`batch`; `--note <n>`, `--where <expr>`, `--json` |
| `obs rename <old> <new>` | Rename + fix `[[wiki-links]]` vault-wide | `--no-fix`, `--dry-run` |
| `obs tags <verb>` | Tag management | `<verb>` ∈ `list`/`rename`/`merge`; `--location frontmatter`/`inline`/`both` |

### Vault & config

| Command | Purpose | Key flags / verbs |
|---------|---------|-------------------|
| `obs init <path>` | Create vault skeleton (`.obsidian/`, `Daily/`, `Templates/`, `.gitignore`) | — |
| `obs config` | Manage configuration | `--vault <path>`, `--list`, `--get <key>` |
| `obs vault` | Vault stats (note count, orphans, top tags) | — |
| `obs doctor` | Health check: broken links, missing frontmatter, stale, orphans | — |
| `obs git <verb>` | Vault git ops | `<verb>` ∈ `status`/`log`/`commit`/`diff`; `--auto`, `-m <msg>`, `--n N`, `--note <n>` |

### Misc

| Command | Purpose | Key flags |
|---------|---------|-----------|
| `obs serve` | Run the MCP server (see §10) | `--transport stdio`/`sse`/`streamable-http`, `--host`, `--port` |
| `obs completions <shell>` | Shell completion script | `<shell>` ∈ `bash`/`zsh` |

---

*See [README.md](../README.md) for the feature matrix and install instructions,
and [FAQ.md](FAQ.md) for troubleshooting.*

