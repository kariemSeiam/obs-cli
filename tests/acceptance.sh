#!/usr/bin/env bash
set -euo pipefail

echo "═══ obs-acceptance ═══"
OBS="${OBS:-$(which obs)}"
OBS="$(cd "$(dirname "$OBS")" && pwd)/$(basename "$OBS")"
echo "binary: $OBS"
echo ""

# Create a temp vault for testing
TMP_VAULT=$(mktemp -d)
trap 'rm -rf "$TMP_VAULT"' EXIT

# ── 1. init ──
echo "── 1. init ──"
"$OBS" init "$TMP_VAULT" 2>&1 | tail -1
[ -d "$TMP_VAULT/.obsidian" ] || {
	echo "FAIL: .obsidian not created"
	exit 1
}
[ -d "$TMP_VAULT/Daily" ] || {
	echo "FAIL: Daily dir not created"
	exit 1
}
[ -d "$TMP_VAULT/Templates" ] || {
	echo "FAIL: Templates dir not created"
	exit 1
}
echo ""

# ── 2. config ──
echo "── 2. config ──"
"$OBS" config --vault "$TMP_VAULT" 2>&1 | tail -1
echo ""

# ── 3. vault ──
echo "── 3. vault ──"
"$OBS" vault 2>&1
echo ""

# ── 4. new ──
echo "── 4. new ──"
"$OBS" new "Test Note" --tags "test,obsidian" --no-edit 2>&1
[ -f "$TMP_VAULT/Test Note.md" ] || {
	echo "FAIL: Test Note.md not created"
	exit 1
}
echo ""

# ── 5. new with template ──
echo "── 5. new with template ──"
echo "Meeting: {{title}}" >"$TMP_VAULT/Templates/meeting.md"
"$OBS" new "Sprint Planning" --template meeting --no-edit 2>&1
grep -q "Meeting: Sprint Planning" "$TMP_VAULT/Sprint Planning.md" || {
	echo "FAIL: template not applied"
	exit 1
}
echo ""

# ── 6. today ──
echo "── 6. today ──"
EDITOR=cat "$OBS" today 2>/dev/null || true
DAILY_FILE="$TMP_VAULT/Daily/$(date +%Y-%m-%d).md"
[ -f "$DAILY_FILE" ] || {
	echo "FAIL: daily note not created"
	exit 1
}
echo ""

# ── 7. capture to daily ──
echo "── 7. capture ──"
echo "quick thought from terminal" | "$OBS" capture 2>&1
grep -q "quick thought from terminal" "$DAILY_FILE" || {
	echo "FAIL: capture not appended"
	exit 1
}
echo ""

# ── 8. capture to named note ──
echo "── 8. capture named ──"
echo "book: The Pragmatic Programmer" | "$OBS" capture --title "Reading List" 2>&1
[ -f "$TMP_VAULT/Reading List.md" ] || {
	echo "FAIL: capture named note not created"
	exit 1
}
grep -q "The Pragmatic Programmer" "$TMP_VAULT/Reading List.md" || {
	echo "FAIL: capture content missing"
	exit 1
}
echo ""

# ── 9. list ──
echo "── 9. list ──"
"$OBS" list 2>&1
echo ""

# ── 10. list --tag ──
echo "── 10. list --tag ──"
"$OBS" list --tag test 2>&1
echo ""

# ── 11. search ──
echo "── 11. search ──"
"$OBS" search "quick thought" 2>&1 | grep -q "quick thought" || {
	echo "FAIL: search failed"
	exit 1
}
echo ""

# ── 12. frontmatter get ──
echo "── 12. frontmatter get ──"
TITLE=$("$OBS" frontmatter get title --note "Test Note" 2>&1)
[ "$TITLE" = "Test Note" ] || {
	echo "FAIL: frontmatter get title='$TITLE'"
	exit 1
}
echo "  title = $TITLE"
echo ""

# ── 13. frontmatter set ──
echo "── 13. frontmatter set ──"
"$OBS" frontmatter set status published --note "Test Note" 2>&1
STATUS=$("$OBS" frontmatter get status --note "Test Note" 2>&1)
[ "$STATUS" = "published" ] || {
	echo "FAIL: frontmatter set status='$STATUS'"
	exit 1
}
echo ""

# ── 14. rename ──
echo "── 14. rename ──"
"$OBS" rename "Test Note" "Renamed Note" 2>&1
[ ! -f "$TMP_VAULT/Test Note.md" ] || {
	echo "FAIL: old file still exists"
	exit 1
}
[ -f "$TMP_VAULT/Renamed Note.md" ] || {
	echo "FAIL: new file not created"
	exit 1
}
echo ""

# ── 15. orphans ──
echo "── 15. orphans ──"
"$OBS" orphans 2>&1 | head -10
echo ""

# ── 16. links ──
echo "── 16. links ──"
"$OBS" links "Renamed Note" 2>&1
echo ""

# ── 17. doctor ──
echo "── 17. doctor ──"
"$OBS" doctor 2>&1
echo ""

# ── 18. tags list ──
echo "── 18. tags list ──"
"$OBS" tags list 2>&1
echo ""

# ── 19. find (no fzf if no tty, just verify it runs) ──
echo "── 19. find ──"
"$OBS" find "Sprint" 2>&1 || true
echo ""

# ── 20. git init + commit ──
echo "── 20. git ──"
cd "$TMP_VAULT"
git init 2>&1 | head -1
git config user.email "test@obs.cli"
git config user.name "Obs CLI"
git add -A && git commit -m "initial vault" 2>&1 | head -1
"$OBS" git status 2>&1
"$OBS" git log --n 3 2>&1
echo ""

# ── 21. open --dry-run ──
echo "── 21. open --dry-run ──"
URI=$("$OBS" open "Renamed Note" --dry-run 2>&1)
echo "$URI" | grep -q "obsidian://" || {
	echo "FAIL: open dry-run"
	exit 1
}
echo "  $URI"
echo ""

# ── 22. completions bash ──
echo "── 22. completions ──"
"$OBS" completions bash 2>&1 | grep -q "_obs_completions" || {
	echo "FAIL: completions bash"
	exit 1
}
"$OBS" completions zsh 2>&1 | grep -q "_obs" || {
	echo "FAIL: completions zsh"
	exit 1
}
echo ""

echo "═══ ALL PASS ═══"
