# FAQ

## General

### What is obs?

`obs` is a command-line interface for Obsidian vaults. It reads and writes markdown files directly in your vault directory — no plugins needed. Think of it as a scripting layer for your knowledge base.

### How is this different from Obsidian's built-in tools?

Obsidian's GUI is excellent for *browsing* and *reading* your notes. `obs` is for operations that work better from a terminal:

- **Capture**: `echo "thought" | obs capture` is faster than opening Obsidian
- **Automation**: batch frontmatter updates, tag renames, link fixing
- **Composition**: pipe results between commands (`obs search "x" | obs open`)
- **Scripting**: cron jobs, git hooks, CI pipelines

### Do I need Obsidian installed?

Not for most commands. `obs` works directly on the markdown files in your vault. You only need Obsidian for the `obs open` command, which launches the GUI. `obs new`, `obs search`, `obs capture` — all work without Obsidian running.

## Installation

### Does obs work on Windows/macOS?

`obs` is pure Python and works on any platform. The `open` command uses `flatpak` on Linux and will fall back to `xdg-open`. On macOS, `open` works with the Obsidian app bundle. On Windows, it uses `start obsidian://...`.

### Can I install without pipx?

Yes — `pip install obs-cli` works too. We recommend `pipx` because it creates an isolated environment and keeps `obs` available globally without polluting your system Python.

### Do I need ruamel.yaml?

Yes. `ruamel.yaml` is the only runtime dependency. It's used for **round-trip**
frontmatter parsing — a plain YAML `dump` would silently rewrite untouched
fields (comments, key order, formatting) on every save, which is how a lot of
note tooling corrupts vaults over time. `obs` keeps your frontmatter byte-stable.

## Usage

### How do I set up my vault?

```bash
# Auto-discover (if Obsidian has registered the vault)
obs vault

# Or set explicitly
obs config --vault ~/Documents/My\ Vault

# Or init a new vault
obs init ~/Documents/My\ Vault
```

### obs can't find my vault

`obs` auto-discovers vaults from Obsidian's registry at:

```
~/.var/app/md.obsidian.Obsidian/config/obsidian/obsidian.json
```

If you're using a portable or AppImage version of Obsidian, the path may differ. Set your vault explicitly:

```bash
obs config --vault /path/to/your/vault
```

### How do I create notes from templates?

Place templates in your vault's `Templates/` directory, then:

```bash
obs new "Meeting Notes" --template meeting
```

Templates can use `{{title}}` which gets replaced with the note title:

```markdown
# {{title}}

**Date:** {{date}}

## Attendees


## Notes


## Action Items
```

### Can I use obs with multiple vaults?

Yes. Specify the vault per-command with `--vault` or switch with `obs config --vault <path>`. Auto-discovery finds all vaults registered in Obsidian.

### Why doesn't the `open` command work?

`obs open` launches Obsidian via the `obsidian://` URI scheme through flatpak. Make sure:

1. Obsidian is installed via flatpak: `flatpak info md.obsidian.Obsidian`
2. Your vault is registered in Obsidian (it needs to have been opened at least once)
3. The vault name matches what's in Obsidian's registry

Try `obs open "note" --dry-run` to see the generated URI without launching.

### How do I search?

```bash
# Full-text search
obs search "query"

# Tag filter on list
obs list --tag project

# Interactive fuzzy find (requires fzf)
obs find

# Find with pre-filter
obs find "API"
```

### How do I rename a note?

```bash
obs rename "Old Title" "New Title"
```

This renames the file and updates every `[[Old Title]]` wiki-link across your entire vault.

### What happens when I capture from stdin?

Without `--title`, `obs capture` appends to today's daily note (creating it if needed):

```bash
echo "reminder: file taxes" | obs capture
# Appends to Daily/2026-06-28.md
```

With `--title`, it creates a new note:

```bash
echo "machine learning paper summary" | obs capture --title "ML Notes"
# Creates ML-Notes.md
```

## Troubleshooting

### obs says "no vault found"

```bash
# List discovered vaults
obs config --list

# Set it manually
obs config --vault /path/to/your/vault
```

### Search is slow

Install `ripgrep` (`rg`) for 10-100x faster searches. `obs` auto-detects it:

```bash
# Ubuntu/Debian
sudo apt install ripgrep

# macOS
brew install ripgrep

# Arch
sudo pacman -S ripgrep
```

### Frontmatter isn't parsing correctly

`obs` parses frontmatter with `ruamel.yaml` in round-trip mode, so it preserves
comments, key order, and scalar formatting on write. If a field looks wrong:

```bash
# Check what obs sees
obs frontmatter get --all --note "your-note" --json
```

If the value is still wrong, the frontmatter likely contains invalid YAML
(e.g. an unquoted value with a `:` in it). Wrap the offending value in quotes
in the source note — `obs` won't rewrite a malformed block, it'll surface the
parse error rather than silently corrupt your note.

### Colors look wrong in my terminal

Set `NO_COLOR=1` to disable all ANSI output:

```bash
NO_COLOR=1 obs list
```

This is automatically enabled when piping to other commands.

## Project

### How is this licensed?

MIT — you can use, modify, and distribute freely.

### Can I contribute?

Absolutely. See [CONTRIBUTING.md](CONTRIBUTING.md) or just open an issue/PR.
