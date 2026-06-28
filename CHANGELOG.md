# Changelog

## 0.1.0 (2026-06-28)

Initial release.

### Features

- **Capture** — pipe stdin to daily notes or named notes (`echo "x" | obs capture`)
- **New** — create notes with templates, tags, frontmatter, and auto-editor
- **Today** — daily note creation with automatic `Daily/YYYY-MM-DD.md` convention
- **Search** — ripgrep-powered full-text search with ranked results and highlighting
- **Find** — interactive fuzzy find via `fzf` with live markdown preview
- **List** — note listing with tag filtering and metadata display
- **Open** — resolve slugs to notes and open in Obsidian via `obsidian://` URI through flatpak
- **Rename** — rename notes with automatic `[[wiki-link]]` updates across the entire vault
- **Frontmatter** — get/set YAML frontmatter fields on individual notes or batch via `--where` expressions
- **Orphans** — find notes with no incoming links
- **Links** — show inbound and outbound wiki-link graphs for any note
- **Doctor** — vault health check: broken links, missing frontmatter, stale notes
- **Tags** — list, rename, and merge tags across the vault
- **Git** — status, log, commit, and diff from within the vault
- **Vault** — stats: note count, orphans, last modified, top tags
- **Config** — vault management with auto-discovery from Obsidian's registry
- **Init** — vault skeleton creation with `.obsidian/`, `Daily/`, `Templates/`
- **Completions** — bash and zsh shell completion generation
- **Vault auto-discovery** — reads Obsidian's `obsidian.json` to find registered vaults
- **Config in TOML** — `~/.config/obs-cli/config.toml`
- **`NO_COLOR` support** — pipe-safe output with automatic ANSI stripping
- **Template substitution** — `{{title}}` replacement in note templates

### Dependencies

- Python 3.10+
- `pyyaml>=6.0` for YAML frontmatter parsing
- Optional: `ripgrep`, `fzf`, `git`, `flatpak`
