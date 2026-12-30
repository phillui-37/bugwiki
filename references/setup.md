Paths in commands are relative to the skill package root unless stated otherwise.

## Install

Follow [README.md](../README.md#install) for dependencies and the platform matrix.
Use a checkout or installed skill as PKG and a **separate** content store.
Installing or updating PKG does not authorize moving any wiki content. See the
[sharing checklist](sharing.md) for a separately reviewed copy.

### Installing with skills.sh

For a global Codex install with the `skills` CLI (tested with 1.13.1), use the
first command once. The second updates only the tracked global `bugwiki` skill.

```sh
npx skills@1.13.1 add phillui-37/bugwiki --skill bugwiki -g -a codex
npx skills@1.13.1 update bugwiki -g
```

Check the source and installed path with `npx skills@1.13.1 list -g --json`.
For Codex, use `~/.agents/skills/bugwiki` as PKG. Check which copy your agent
loads and where the `wiki` launcher points. Back up local package edits before
an update. A local path install is skipped by `update`. To refresh it, repeat
`add` with the updated local path. Keep one manager per installed directory.

### Content store

For macOS, once this package exists at the chosen path:

```sh
export BUGWIKI_PKG="$HOME/.agents/skills/bugwiki"  # replace if installed elsewhere
export WIKI_HOME="$HOME/.agents/wiki"
mkdir -p "$HOME/.local/bin"
bash "$BUGWIKI_PKG/scripts/wiki" init "$WIKI_HOME"  # new store only
ln -sf "$BUGWIKI_PKG/scripts/wiki" "$HOME/.local/bin/wiki"
export PATH="$HOME/.local/bin:$PATH"
git -C "$WIKI_HOME" init
wiki verify --migration
wiki list
```

Configure Git identity before the first dream commit. New stores ignore raw
exports and checkpoints, while facts, solutions and reports remain trackable.
Persist PATH and any non-default WIKI_HOME. Code upgrades do not reinitialize
content. Legacy clone-as-store installations are not the supported dream setup.
The CLI requires Python 3.9 or newer and uses only the Python standard library.
Its `scripts/wiki`, `scripts/wiki.cmd`, and `scripts/wiki.ps1` launchers provide
the same commands on macOS, Linux, and Windows. Separately installed native
adapters follow their own README.

The existing pre-schema pages need no edit: `kind` is derived from the path,
relative-path edges remain supported, and new fields remain optional for legacy
pages. [PROTOCOL.md](../PROTOCOL.md) distinguishes CLI checks from agent policies.
