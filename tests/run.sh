#!/usr/bin/env bash
# Offline regression suite. No network or live Alma calls; temporary files stay in the workspace.
# Run: tests/run.sh
set -uo pipefail

PKG="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WIKI_BIN="$PKG/scripts/wiki"
TMP_PARENT="$PKG/.agents/test-tmp"
mkdir -p "$TMP_PARENT"
TMPDIR="$TMP_PARENT"; export TMPDIR
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"; rmdir "$TMP_PARENT" 2>/dev/null || true' EXIT
pass=0; fail=0

ok()   { pass=$((pass+1)); printf '  ok   %s\n' "$1"; }
bad()  { fail=$((fail+1)); printf '  FAIL %s\n' "$1"; [ -n "${2:-}" ] && printf '       %s\n' "$2"; }
expect_eq() { # expect_eq <label> <expected> <actual>
  if [ "$2" = "$3" ]; then ok "$1"; else bad "$1" "expected [$2] got [$3]"; fi
}
expect_rc() { # expect_rc <label> <expected-rc> <cmd...>
  local label="$1" want="$2"; shift 2
  "$@" >/dev/null 2>&1
  local got=$?
  if [ "$got" = "$want" ]; then ok "$label"; else bad "$label" "expected rc $want got $got"; fi
}

seed() { # seed <dir> — a content root with the pre-schema page shape
  local d="$1"
  mkdir -p "$d/solutions/demo" "$d/facts" "$d/reports" "$d/.raw" "$d/templates"
  cp "$PKG/assets/README.md" "$d/README.md" 2>/dev/null || printf '# wiki\n' > "$d/README.md"
  cp "$PKG/assets/LESSONS.md" "$d/LESSONS.md" 2>/dev/null || printf '# Lessons\n' > "$d/LESSONS.md"
  cat > "$d/solutions/demo/legacy-page.md" <<'EOF'
---
title: A legacy page that predates the schema
status: active
env: macOS
tags: [demo]
recurrence: 1
oneliner: Legacy pages carry no kind field and must still read correctly.
first_seen: 2026-11-01
last_seen: 2026-11-01
last_verified: 2026-11-01
related: [../demo/legacy-other.md]
---

# A legacy page

Body.
EOF
  cat > "$d/solutions/demo/legacy-other.md" <<'EOF'
---
title: Another legacy page
status: verified
recurrence: 1
oneliner: Second page, target of a relative-path edge.
first_seen: 2026-11-01
last_seen: 2026-11-01
last_verified: 2026-11-01
---

# Another legacy page
EOF
}

echo "1. pre-schema pages read with zero edits"
seed "$TMP/a"
export WIKI_HOME="$TMP/a"
case "$(bash "$WIKI_BIN" show legacy-page | head -1)" in
  *"[solution"*) ok "kind inferred from path (no kind field in the page)" ;;
  *) bad "kind inferred from path (no kind field in the page)" "$(bash "$WIKI_BIN" show legacy-page | head -1)" ;;
esac
expect_eq "list sees both pages" "2" "$(bash "$WIKI_BIN" list | wc -l | tr -d ' ')"
expect_eq "relative-path edge resolves" "1" "$(bash "$WIKI_BIN" show legacy-page | grep -c 'legacy-other.md')"
expect_rc "verify passes on legacy pages" 0 bash "$WIKI_BIN" verify
expect_rc "lint passes with status: active" 0 bash "$WIKI_BIN" lint

echo "2. supersession chain resolves past one hop"
seed "$TMP/b"; export WIKI_HOME="$TMP/b"
mkfact() { # mkfact <slug> <status> <supersedes-csv>
  cat > "$TMP/b/facts/$1.md" <<EOF
---
slug: $1
kind: fact
status: $2
maturity: distilled
scope: repo:demo
source: [thread:t]
valid_from: 2026-11-0${3:-1}
recorded_at: 2026-11-01
verified_at: 2026-11-05
expires: null
supersedes: [$4]
contradicts: []
recurrence: 1
last_seen: 2026-11-05
---

# $1
EOF
}
mkfact f-a obsolete 1 ""
mkfact f-b obsolete 2 "f-a"
mkfact f-c verified 3 "f-b"
out="$(bash "$WIKI_BIN" show f-a)"
case "$out" in
  *"chain 2: f-c"*) ok "chain reaches the tail (A<-B<-C)" ;;
  *) bad "chain reaches the tail (A<-B<-C)" "$(printf '%s' "$out" | tr '\n' '|')" ;;
esac
case "$out" in
  *"superseded/contradicted by"*) ok "inbound edge printed" ;;
  *) bad "inbound edge printed" ;;
esac

echo "3. a dead edge fails lint and verify"
seed "$TMP/c"; export WIKI_HOME="$TMP/c"
printf '\nrelated: [./does-not-exist.md]\n' >> "$TMP/c/solutions/demo/legacy-other.md"
# the appended key lands outside frontmatter on purpose: neither parser may crash
expect_rc "verify tolerates a stray key" 0 bash "$WIKI_BIN" verify

echo "4. dead edge inside frontmatter is caught"
seed "$TMP/d"; export WIKI_HOME="$TMP/d"
python3 - "$TMP/d/solutions/demo/legacy-other.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read().replace("last_verified: 2026-11-01", "last_verified: 2026-11-01\nrelated: [nope-not-here]")
open(p, "w").write(s)
PY
expect_rc "lint rejects an unresolvable edge" 1 bash "$WIKI_BIN" lint
expect_rc "verify rejects an unresolvable edge" 1 bash "$WIKI_BIN" verify

echo "5. per-kind status vocabulary"
seed "$TMP/e"; export WIKI_HOME="$TMP/e"
cat > "$TMP/e/facts/bad-status.md" <<'EOF'
---
slug: bad-status
kind: fact
status: workaround
recorded_at: 2026-11-06
verified_at: 2026-11-06
recurrence: 1
last_seen: 2026-11-06
---

# bad
EOF
expect_rc "a solution status on a fact is rejected" 1 bash "$WIKI_BIN" verify

echo "5b. a fact with no body fails lint"
seed "$TMP/e2"; export WIKI_HOME="$TMP/e2"
cat > "$TMP/e2/facts/stub.md" <<'EOF'
---
slug: stub
title: a stub
kind: fact
status: open
recorded_at: 2026-11-06
verified_at: 2026-11-06
recurrence: 1
last_seen: 2026-11-06
---

# stub
EOF
expect_rc "an empty fact body is rejected" 1 bash "$WIKI_BIN" lint

echo "6. staleness is per kind"
seed "$TMP/f"; export WIKI_HOME="$TMP/f"
cat > "$TMP/f/facts/expired.md" <<'EOF'
---
slug: expired
kind: fact
status: verified
maturity: distilled
recorded_at: 2026-10-01
verified_at: 2026-10-01
expires: 2026-10-15
recurrence: 1
last_seen: 2026-10-01
---

# expired fact
EOF
case "$(bash "$WIKI_BIN" stale)" in
  *"expired"*) ok "an expired fact is reported" ;;
  *) bad "an expired fact is reported" ;;
esac

echo "7. index is idempotent"
seed "$TMP/g"; export WIKI_HOME="$TMP/g"
bash "$WIKI_BIN" index >/dev/null; cp "$TMP/g/README.md" "$TMP/g.r1"
bash "$WIKI_BIN" index >/dev/null
if cmp -s "$TMP/g.r1" "$TMP/g/README.md"; then ok "second index run is a no-op"; else bad "second index run is a no-op"; fi

echo "8. resumable dream workflow public CLI regressions"
if python3 "$PKG/tests/test_dream_workflow.py"; then ok "progress, acknowledgements and scoped commit"; else bad "progress, acknowledgements and scoped commit"; fi

echo "9. Alma tool hook source and privacy boundaries"
if python3 "$PKG/tests/test_dream_alma_hook.py"; then ok "nightly dream tool metadata stays scoped and private"; else bad "nightly dream tool metadata stays scoped and private"; fi

echo "10. find spans both kinds and resolves a cross-kind edge"
seed "$TMP/j"; export WIKI_HOME="$TMP/j"
cat > "$TMP/j/facts/f-demo.md" <<'EOF'
---
slug: f-demo
kind: fact
status: verified
recorded_at: 2026-11-06
verified_at: 2026-11-06
recurrence: 1
last_seen: 2026-11-06
related: [../solutions/demo/legacy-other.md]
---

# a fact about a zzz-unique-token
EOF
case "$(bash "$WIKI_BIN" find zzz-unique-token)" in
  *"facts/f-demo.md"*) ok "find searches facts, not only solutions" ;;
  *) bad "find searches facts, not only solutions" ;;
esac
expect_rc "a fact may link into solutions/" 0 bash "$WIKI_BIN" verify

echo "11. dream exporter behavior through the public command"
if python3 "$PKG/tests/test_dream_export.py"; then ok "generic and explicit Alma exporter contracts"; else bad "generic and explicit Alma exporter contracts"; fi

echo "12. historical source recovery through the public command"
if (cd "$PKG" && python3 -m unittest tests.test_dream_original); then ok "historical evidence fallback and coverage"; else bad "historical evidence fallback and coverage"; fi

echo "13. nothing is written outside the content root"
seed "$TMP/i"; export WIKI_HOME="$TMP/i"
before="$(find "$PKG" -newer "$PKG/scripts/wiki" -not -path "*/.git/*" -type f 2>/dev/null | wc -l | tr -d ' ')"
bash "$WIKI_BIN" index >/dev/null; bash "$WIKI_BIN" verify >/dev/null 2>&1
after="$(find "$PKG" -newer "$PKG/scripts/wiki" -not -path "*/.git/*" -type f 2>/dev/null | wc -l | tr -d ' ')"
expect_eq "package untouched by a run" "$before" "$after"

echo "14. regression: separated-store init uses the shipped scripts entrypoint"
export WIKI_HOME="$TMP/fresh-store"
# Explicit target first: the pre-fix command must not fall back to the real HOME.
bash "$WIKI_BIN" init "$WIKI_HOME" >"$TMP/init.out" 2>"$TMP/init.err"
expect_eq "fresh init exits successfully" "0" "$?"
expect_eq "fresh init has no missing bin/wiki error" "" "$(cat "$TMP/init.err")"
case "$(cat "$TMP/init.out")" in
  *"$PKG/scripts/wiki"*) ok "init prints the real package entrypoint" ;;
  *) bad "init prints the real package entrypoint" ;;
esac
expect_rc "init writes the content index" 0 grep -q '<!-- index:start -->' "$WIKI_HOME/README.md"
expect_rc "fresh store verifies" 0 bash "$WIKI_BIN" verify --migration
# Isolate HOME so a regression cannot initialize the user's real store.
env HOME="$TMP/isolated-home" WIKI_HOME="$TMP/env-store" bash "$WIKI_BIN" init >"$TMP/env-init.out" 2>&1
expect_rc "init without a target honors WIKI_HOME" 0 test -f "$TMP/env-store/README.md"
expect_rc "init does not use HOME when WIKI_HOME is set" 1 test -d "$TMP/isolated-home/.agents/wiki"
git -C "$WIKI_HOME" init -q
git -C "$WIKI_HOME" config user.name 'Bugwiki Test'
git -C "$WIKI_HOME" config user.email 'bugwiki-test@example.invalid'
expect_rc "fresh store ignores raw transcripts" 0 git -C "$WIKI_HOME" check-ignore .raw/example.txt
expect_rc "fresh store can version dream reports" 1 git -C "$WIKI_HOME" check-ignore reports/example.dream.md
expect_rc "fresh store can version solutions" 1 git -C "$WIKI_HOME" check-ignore solutions/demo/example.md
expect_rc "commit without a processed manifest is rejected" 1 bash "$WIKI_BIN" dream commit
expect_eq "no report is fabricated before completion" "0" "$(git -C "$WIKI_HOME" ls-files 'reports/*.dream.md' | wc -l | tr -d ' ')"

echo "15. bounded wiki discovery, validation, and move"
seed "$TMP/z"; export WIKI_HOME="$TMP/z"
cp "$TMP/z/solutions/demo/legacy-other.md" "$TMP/z/solutions/demo/old.md"
sed -i.bak 's/title: Another legacy page/title: Obsolete unique-term page/; s/status: verified/status: obsolete/' "$TMP/z/solutions/demo/old.md"; rm -f "$TMP/z/solutions/demo/old.md.bak"
case "$(bash "$WIKI_BIN" find unique-term)" in *"obsolete hidden"*) ok "find hides obsolete matches";; *) bad "find hides obsolete matches" "$(bash "$WIKI_BIN" find unique-term)";; esac
case "$(bash "$WIKI_BIN" find --all unique-term)" in *"old.md"*) ok "find --all includes obsolete";; *) bad "find --all includes obsolete";; esac
bash "$WIKI_BIN" index >/dev/null; cp "$TMP/z/README.md" "$TMP/z/index.once"
bash "$WIKI_BIN" index >/dev/null
expect_rc "index remains idempotent" 0 cmp -s "$TMP/z/index.once" "$TMP/z/README.md"
expect_rc "index has active grouping" 0 grep -q '### Where to start' "$TMP/z/README.md"
expect_rc "index separates obsolete" 0 grep -q 'Obsolete / historical (1)' "$TMP/z/README.md"
cat > "$TMP/z/solutions/demo/renamed.md" <<'EOF'
---
slug: wrong-slug
title: Renamed page
status: verified
recurrence: 1
first_seen: 2026-11-01
last_seen: 2026-11-01
last_verified: 2026-11-01
---

# Renamed page
EOF
expect_rc "verify rejects slug mismatch" 1 bash "$WIKI_BIN" verify
expect_rc "lint rejects slug mismatch" 1 bash "$WIKI_BIN" lint
sed -i.bak 's/slug: wrong-slug/slug: renamed/' "$TMP/z/solutions/demo/renamed.md"; rm -f "$TMP/z/solutions/demo/renamed.md.bak"
printf '\n[[missing-target]] and `[[example-only]]` [[solutions/demo/legacy-page.md]]\n' >> "$TMP/z/solutions/demo/renamed.md"
expect_rc "verify rejects dead body wikilink" 1 bash "$WIKI_BIN" verify
expect_rc "lint rejects dead body wikilink" 1 bash "$WIKI_BIN" lint
sed -i.bak 's/\[\[missing-target\]\] and //' "$TMP/z/solutions/demo/renamed.md"; rm -f "$TMP/z/solutions/demo/renamed.md.bak"
expect_rc "verify ignores backtick wikilink example" 0 bash "$WIKI_BIN" verify
case "$(bash "$WIKI_BIN" lint 2>&1)" in *"advisory: path wikilink"*) ok "lint treats path links as advisory";; *) bad "lint treats path links as advisory" "$(bash "$WIKI_BIN" lint 2>&1)";; esac
cat > "$TMP/z/facts/alias.md" <<'EOF'
---
slug: alias
title: Shared alias test fact
aliases: ["shared, name", second-alias]
kind: fact
status: open
recurrence: 1
recorded_at: 2026-11-01
verified_at: 2026-11-01
last_seen: 2026-11-01
---

# Shared alias test fact

Evidence and body text long enough to exceed the two hundred character threshold required by wiki lint for fact pages, verifying that duplicate aliases fail lint on their own rather than failing due to a thin body.
EOF
sed -i.bak 's/tags: \[demo\]/tags: [demo]\naliases: ["shared, name"]/' "$TMP/z/solutions/demo/legacy-page.md"; rm -f "$TMP/z/solutions/demo/legacy-page.md.bak"
expect_rc "lint rejects shared alias" 1 bash "$WIKI_BIN" lint
sed -i.bak '/^aliases:/d' "$TMP/z/solutions/demo/legacy-page.md"; rm -f "$TMP/z/solutions/demo/legacy-page.md.bak"
python3 - "$TMP/z/solutions/demo/legacy-page.md" <<'PY'
import sys
p=sys.argv[1]; s=open(p).read().replace('related: [../demo/legacy-other.md]', 'related: [../demo/legacy-other.md]').replace('Body.', 'See [[legacy-other]] and `[[legacy-other]]`.')
open(p,'w').write(s)
PY
sed -i.bak 's/^title: Another legacy page/slug: legacy-other\ntitle: Another legacy page/' "$TMP/z/solutions/demo/legacy-other.md"; rm -f "$TMP/z/solutions/demo/legacy-other.md.bak"
bash "$WIKI_BIN" mv legacy-other solutions/demo/new-place.md >/dev/null
expect_rc "mv moves and updates slug" 0 grep -q '^slug: new-place$' "$TMP/z/solutions/demo/new-place.md"
expect_rc "mv rewrites frontmatter edge" 0 grep -q 'related: \[new-place\]' "$TMP/z/solutions/demo/legacy-page.md"
expect_rc "mv rewrites body link" 0 grep -q 'See \[\[new-place\]\]' "$TMP/z/solutions/demo/legacy-page.md"
expect_rc "mv preserves inline code wikilink" 0 grep -q '`\[\[legacy-other\]\]`' "$TMP/z/solutions/demo/legacy-page.md"
expect_rc "verify passes after mv" 0 bash "$WIKI_BIN" verify

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
