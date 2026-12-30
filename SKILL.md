---
name: bugwiki
description: "Use before debugging or relying on remembered state, and for a costly fix or verified fact worth retaining. Manual on-demand store, including review before sharing knowledge across machines. Nightly dream automation is retired."
---

# bugwiki

Use before debugging or acting on recalled operational state. Resolve the installed CLI and its content root first. The repository's macOS, Linux, and Windows launchers all run the same Python CLI; separately installed native adapters may have a different schema.

1. Search an exact error, identifier or filename with `wiki find`. Start with at most two matching nodes; follow supersession to the current end.
2. Obsolete, conflicting or expired state is not a current answer. An open fact needs verification. Inspect sources if the adapter cannot traverse links.
3. If nothing useful appears within 60 seconds, investigate directly. When a node helps, record recurrence/last_seen according to the adapter's contract.

Keep code and the machine-local knowledge store separate. Never store credentials. A solution needs real investigation cost; a fact needs traceable evidence. Preserve old state and supersession when a fact changes.

## Sharing across machines

Keep `WIKI_HOME` local. Never sync it automatically or bundle it with the skill. Share only a separate, sanitized copy of knowledge that applies to multiple machines. Never share private or machine-specific data, raw LDF receipts or other raw evidence.

Before any transfer, require explicit human approval for the exact copy (SHA-256 of its final bytes) and each named destination machine and path. Missing or mismatched approval means stop. Any edit or target change requires fresh review. Stage separately on arrival. On a conflict, stop and preserve both versions without overwriting either.

These are agent instructions. The CLI does not enforce sharing permissions. Follow the [sharing checklist](references/sharing.md) before export or import.

## References

- For a write, validity/schema question or unsupported command, read [read/write contracts](references/read-write.md).
- For lightweight periodic housekeeping and consolidation (macOS, Linux, Windows), read [housekeep](references/housekeep.md).
- Only for installation/migration, read [setup](references/setup.md) and the [README](README.md).
- **Nightly dream automation is retired**: do not schedule or run dream passes in normal workflows (historical notes remain in [dream policy](references/dream.md) and [recovery](docs/dream-recovery.md) for legacy reference only).
