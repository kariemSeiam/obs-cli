# Changelog

## 0.3.0 (2026-07-19)

### Added (MCP server)

- **Resources** — the vault as addressable content: `obs://note/{path}`,
  `obs://daily/{date}`, `obs://tag/{tag}`. MCP clients can read a note by
  URI instead of a tool call. (Previously the server exposed only tools.)
- **Prompts** — encoded workflows `daily_review` and `link_note` so the
  server teaches connecting clients how to work the vault.
- **`dry_run` preview on mutating tools** — `rename_note` and `delete_note`
  now accept `dry_run=true` to preview the change (backlinks that would
  break, files that would move) before anything is written. `delete_note`
  still requires `confirm=true`; the two are independent gates.
- **`instructions`** string on the server describing the safety contract, so
  any connected client learns the rules without external docs.

### Docs

- **Accuracy pass across all docs** — aligned `__version__` (`src/obs/__init__.py`)
  to `0.2.1`; removed the broken `assets/demo.gif` reference from README;
  fixed CONTRIBUTING's obsolete "single-file" claim (it's a package now) and
  added `pytest` + the `mcp` extra + the zero-`pyright`-errors target; corrected
  FAQ's dependency claim (`ruamel.yaml`, not `pyyaml`); added `obs serve` to the
  README command list; added a full MCP deep-dive (§10) and a code-verified
  Command Reference appendix to GUIDE.

## 0.2.1 (2026-07-12)

### Fixed

- **`_find_note` (used by `get_note`/`patch_note`/`open`/`rename`/
  `frontmatter`/`delete`/`section` — everywhere a title resolves to a
  file) had no ambiguity protection**, unlike the strict link-graph
  resolver added in 0.2.0. A vault whose `.venom/`-style scaffolding
  repeats filenames like `CONTEXT.md`/`MEMORY.md` across many project
  folders would have a bare `--note CONTEXT` silently resolve to
  whichever file `rglob` happened to list first — not necessarily the
  right one. Now: ambiguous bare titles refuse with a clear error
  listing every match and how to disambiguate (`Qualify with a folder,
  e.g. 'Studio/.venom/CONTEXT'`). Added path-qualified lookup
  (`--note "folder/Note"`, path-suffix matched, mirroring the link
  resolver) so ambiguous titles have a real, direct fix.

## 0.2.0 (2026-07-12)

Correctness and safety pass.

### Fixed

- **Orphans/links/doctor broken for any filename with a space** — link
  targets were slugified (`Meeting Notes` → `Meeting-Notes`) before being
  compared to raw file stems, which never went through the same
  transform. Result: `obs orphans` and `obs links` never detected
  incoming links on a vault using Obsidian's own default naming
  convention (spaces in titles). Two mutually-linked notes both got
  reported as orphans. Replaced with a strict resolver (exact/
  case-insensitive stem match, or path-suffix match for
  `[[folder/Note]]` links) used consistently across orphans/links/
  doctor — no slugification, no substring fuzz-matching that could
  invent a link edge that was never written. Ambiguous bare titles
  (same stem in two folders) now resolve to "unresolved" rather than
  silently picking one.
- `doctor`'s broken-link check previously used a substring-fallback
  resolver that could mask genuinely broken links (e.g. `[[Meeting]]`
  would silently match `Meeting Notes.md`). It now uses the same strict
  resolver as everything else, so it may report links it previously
  missed.
- Frontmatter writes (`frontmatter set/batch`, `tags rename/merge`,
  `rename`) previously round-tripped through `yaml.safe_dump`, which
  silently dropped comments, reordered keys alphabetically, and
  reformatted untouched scalars (e.g. `tags: [a, b]` → block style) on
  *every* save — even when only one field changed. Swapped to
  `ruamel.yaml` round-trip mode: untouched keys keep their original
  comments, order, and formatting.
- **`obs new`/`obs rename` hyphenated every filename** (`Project Alpha`
  → `Project-Alpha.md`), which doesn't match how a natural
  `[[Project Alpha]]` wikilink is written — silently breaking
  incoming-link/orphan detection for every note the tool itself
  created, i.e. reintroducing the class of bug above via a different
  path. Filenames now preserve spaces and only sanitize characters
  actually illegal on the filesystem (`\ / : * ? " < > |`), replacing
  them with a space rather than deleting them (deleting would glue
  adjacent words together — `Q3/Q4 Report` → `Q3Q4 Report`).
- `frontmatter get --json` crashed on any note with a bare date field
  (`created: 2026-01-01`) — ruamel round-trips it to a real
  `datetime.date`, which `json.dumps` can't serialize without help.

### Added

- **Delete** — `obs delete <note>` was entirely missing. Interactive
  confirmation when stdin is a TTY, `--yes`/`-y` to skip it for scripted
  use; refuses outright (no silent delete) when stdin isn't a TTY and
  `--yes` wasn't passed. Warns about any notes that still link to the
  deleted note (now-broken references) using the same link graph.
- **Section addressing** — `obs section`/`obs patch` read/write a single
  heading (supports nested `Parent::Child`), a `^block-id` paragraph, or
  a frontmatter field without touching the rest of the note. Replacing
  a heading preserves the heading line; replacing a block preserves the
  `^block-id` anchor even if the replacement content omits it, so other
  notes' links to it don't silently break. `--create-if-missing` appends
  a new heading section when the target doesn't exist yet.
- **Document map** — `obs map <note>` lists headings (with level),
  block-reference ids, and frontmatter keys.
- **Richer `--where` filtering** — OR-groups of AND-clauses (e.g.
  `"tag:#project OR tag:#urgent"`), plus new `path:` and `content:`
  fields. Now also available on `obs list --where`, not just
  `frontmatter batch`.
- **Inline tag management** — `obs tags list/rename/merge --location
  {frontmatter,inline,both}` now reaches `#tags` written directly in
  note bodies, not just the frontmatter `tags:` array. Code-fence and
  inline-code spans are protected (a `#define` inside a code block is
  never treated as a tag).
- **Pagination** — `obs list`/`obs search` accept `--cursor`/`--limit`
  for large vaults; opaque offset-encoded cursor, omitted on the last
  page, hard error on an invalid cursor.
- **MCP server** (`obs.mcp_server`, optional `pip install "obs-cli[mcp]"`)
  — every reference Obsidian MCP server either shells out to Obsidian's
  Local REST API community plugin or requires the Obsidian app running.
  This one needs neither: it's a thin MCP wrapper over the exact same
  vault-file primitives the CLI uses, so an MCP client gets native tool
  calls (`list_notes`, `get_note`, `search_notes`, `write_note`,
  `patch_note`, `manage_frontmatter`, `manage_tags`, `get_links`,
  `list_orphans`, `delete_note`, `rename_note`, `doctor`) with zero GUI
  dependency. Run via `obs-mcp` or `python -m obs.mcp_server`.

### Dependencies

- Python 3.10+
- `ruamel.yaml>=0.18` for round-trip YAML frontmatter parsing (replaces
  `pyyaml`)
- Optional: `ripgrep`, `fzf`, `git`, `flatpak`, `mcp>=1.9` (for the MCP
  server, via the `mcp` extra)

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
