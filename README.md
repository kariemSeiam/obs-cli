<p align="center">
  <img src="https://raw.githubusercontent.com/kariemseiam/obs-cli/main/assets/obs-logo.svg" alt="obs" width="200">
</p>

<h1 align="center">obs — Obsidian CLI</h1>

<p align="center">
  <b>Capture, search, and manage your Obsidian vault from the terminal.</b><br>
  <i>Your knowledge base, piped through the shell.</i>
</p>

<p align="center">
  <a href="#quick-start"><b>Quick Start</b></a> •
  <a href="#features"><b>Features</b></a> •
  <a href="#commands"><b>Commands</b></a> •
  <a href="docs/GUIDE.md"><b>Guide</b></a> •
  <a href="docs/FAQ.md"><b>FAQ</b></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/obs-cli/">
    <img src="https://img.shields.io/pypi/v/obs-cli?style=flat-square&label=version&color=blue" alt="PyPI">
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-green.svg?style=flat-square" alt="License">
  </a>
  <a href="https://pypi.org/project/obs-cli/">
    <img src="https://img.shields.io/pypi/pyversions/obs-cli?style=flat-square" alt="Python versions">
  </a>
  <a href="https://github.com/kariemseiam/obs-cli">
    <img src="https://img.shields.io/github/stars/kariemseiam/obs-cli?style=flat-square&logo=github" alt="Stars">
  </a>
</p>

<br>

<!-- A real terminal recording (e.g. asciinema) can be dropped in at
     assets/demo.gif — intentionally omitted so the README never links
     to a missing asset. -->

---

## Quick Start

```bash
# Install
pipx install obs-cli

# Set your vault
obs config --vault ~/my-vault

# Capture a thought
echo "meeting with design team tomorrow" | obs capture

# Create a note
obs new "Project Architecture" --tags design,architecture --open

# Search everything
obs search "API design"
```

**That's it.** No plugins. No configuration files to learn. `obs` talks to your vault files directly — read, write, open.

---

## Features

| Feature | Description |
|---------|-------------|
| ⚡ **Capture** | Pipe ideas from anywhere — stdin becomes a note in under 100ms |
| 🔍 **Search** | ripgrep-powered full-text search with ranked results and highlighting |
| 📂 **List & Filter** | List notes, filter by tag, see metadata at a glance |
| 🖱️ **fzf Integration** | Interactive fuzzy find with live markdown preview |
| 🔗 **Wiki-Link Graph** | Rename notes and auto-fix every `[[link]]` across your vault |
| 📋 **Frontmatter** | Get/set YAML frontmatter fields — single notes or batch |
| 🏥 **Doctor** | Health check: broken links, missing frontmatter, stale notes |
| 🏷️ **Tags** | List, rename, and merge tags across your entire vault |
| 📅 **Daily Notes** | Create and append to daily notes automatically |
| 🧩 **Templates** | Note creation with template substitution (`{{title}}`) |
| 🔗 **Obsidian URI** | Open any note in Obsidian via `obsidian://` through flatpak |
| 🐙 **Git** | Status, log, commit, diff — vault operations without leaving the terminal |
| 🎨 **Colors** | Clean ANSI output with `NO_COLOR` support for piping |
| 🐚 **Completions** | Bash and Zsh shell completion generation |
| ✂️ **Section Patching** | Surgically append/prepend/replace a heading, `^block-id`, or frontmatter field — leaves the rest of the note untouched |
| 🗺️ **Document Map** | Headings, block references, and frontmatter keys for any note |
| 🏷️ **Inline Tags** | Tag management reaches `#tags` written in note bodies too, not just frontmatter — code-fence/inline-code safe |
| 🗑️ **Delete** | Permanently delete a note, with confirmation and now-broken-link warnings |
| 🔌 **MCP Server** | Optional native MCP tool-call interface — zero Obsidian GUI/plugin dependency |

---

## Commands

```
obs new <title>          Create a note (template, tags, open in Obsidian)
obs today                Create/open your daily note
obs capture              Stdin → daily note (or named with --title)
obs open <title>         Open any note in Obsidian GUI
obs search <query>       Full-text search with ranking
obs find [query]         Interactive fzf with live preview
obs list [--tag T]       List notes, filter by tag
obs rename <old> <new>   Rename + fix all [[wiki-links]] vault-wide
obs delete <note>        Permanently delete a note (confirms, warns on broken links)
obs section <note>       Read a heading/block/frontmatter section
obs map <note>           Document map: headings, blocks, frontmatter keys
obs patch <note> <op>    Surgically append/prepend/replace a section
obs frontmatter get/set  Read/write YAML frontmatter
obs frontmatter batch    Bulk update with --where filter
obs links <note>         Show incoming + outgoing links
obs orphans              Find notes nobody links to
obs doctor               Check vault health
obs tags list/rename     Tag management (--location frontmatter/inline/both)
obs git status/log/diff  Vault git operations
obs vault                Vault stats
obs serve [--transport] Run the MCP server (agent interface)
obs completions bash/zsh Shell completions
```

### Section patching

```bash
# Read a section (supports nested headings)
obs section Roadmap --heading "Q3::Milestones"

# Replace it — heading line itself is preserved
obs patch Roadmap replace "- Ship v2\n- Close beta" --heading "Q3::Milestones"

# Append under a heading that may not exist yet
obs patch Notes append "New idea." --heading Ideas --create-if-missing

# Patch a ^block-id paragraph — the anchor survives even if you don't repeat it
obs patch Notes replace "Updated paragraph." --block key-insight
```

### MCP server

For MCP clients (Claude Code, Claude Desktop, etc.) — native tool calls
instead of shelling out, with **no Obsidian app or Local REST API plugin
required** (every other Obsidian MCP server needs one or both):

```bash
pipx install "obs-cli[mcp]"
claude mcp add obs-vault -- obs-mcp
```

The server exposes the vault through **all three MCP primitives**:

- **Tools** (12, structured) — `list_notes`, `get_note` (with section /
  block / frontmatter addressing + document-map), `search_notes`,
  `write_note`, `patch_note`, `manage_frontmatter`, `manage_tags`,
  `get_links`, `list_orphans`, `delete_note`, `rename_note`, `doctor`.
  Mutating tools are gated: `delete_note` requires `confirm=true`, and
  `rename_note` / `delete_note` accept `dry_run=true` to **preview** the
  change (backlinks that would break, files that would move) before
  anything is written — plan-then-act, never blind.
- **Resources** — the vault as addressable content: `obs://note/{path}`,
  `obs://daily/{date}`, `obs://tag/{tag}`. Read a note via its URI instead
  of a tool call.
- **Prompts** — encoded workflows (`daily_review`, `link_note`) so the
  server teaches connecting clients *your* way of working with notes.

The server ships an `instructions` string describing this safety contract,
so any client that connects learns the rules without external docs.

### Query expressions

Filter notes with expressive queries:

```bash
# Tag filter
obs list --tag project

# Batch frontmatter with conditions
obs frontmatter set status archived --where "tag:#project AND modified:>90d"

# Search with context
obs search "rate limiting" 
```

---

## Why obs?

**Obsidian has a beautiful GUI.** It's the best tool for browsing, reading, and linking your notes. But there's a class of operations that a GUI handles poorly:

- **Capture** — a thought hits while you're in a terminal. Opening Obsidian takes 5+ seconds. `echo "idea" | obs capture` takes 100ms.
- **Automation** — batch-update frontmatter on 50 notes, rename a tag across your vault, check for broken links. These are systematic operations that belong in a script.
- **Composition** — `obs find "system design" | xargs obs open` pipes the graph explorer into the GUI. `obs search "TODO" | grep -c ""` counts your open items. The CLI composes; the GUI doesn't.
- **Shell integration** — cron jobs, git hooks, CI pipelines, editor plugins. Anywhere you can run a shell command, `obs` works.

**The vault is a database. The GUI is your spreadsheet view. obs is SQL.**

---

## Installation

### pipx (recommended)

```bash
pipx install obs-cli
```

### pip

```bash
pip install obs-cli
```

### From source

```bash
git clone https://github.com/kariemseiam/obs-cli.git
cd obs-cli
pipx install .
```

### Completions

```bash
# Bash
obs completions bash > /usr/local/share/bash-completion/completions/obs

# Zsh
obs completions zsh > /usr/local/share/zsh/site-functions/_obs
```

---

## Requirements

- **Python 3.10+** — stdlib only, plus `ruamel.yaml` for round-trip frontmatter parsing (preserves comments, key order, and scalar formatting on every write — a plain YAML dump would silently rewrite untouched fields on save)
- **Obsidian** (optional) — for the `open` command (flatpak or AppImage)
- **ripgrep** (optional) — faster search with `rg`
- **fzf** (optional) — interactive `find` preview mode
- **git** (optional) — `git` subcommands

---

## Documentation

- **[GUIDE.md](docs/GUIDE.md)** — full walkthrough with examples
- **[FAQ.md](docs/FAQ.md)** — common questions and troubleshooting
- **[CHANGELOG.md](CHANGELOG.md)** — version history

---

## Contributing

1. Fork the repo
2. Create a branch: `git checkout -b feature/my-feature`
3. Install in dev mode: `pip install -e ".[dev,mcp]"`
4. Run the test suites:
   - `pytest` — the unit/integration suite (preferred, fast, no network)
   - `bash tests/acceptance.sh` — end-to-end smoke test against a temp vault
5. Submit a PR

We respond to all PRs within 48 hours.

---

## License

MIT © [Kariem Seiam](mailto:kariem@seiam.dev)

---

<p align="center">
  <sub>Built for the terminal. Powered by Obsidian vaults. Made by Kariem.</sub>
</p>
