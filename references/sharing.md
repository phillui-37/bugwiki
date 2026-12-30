# Sharing checklist

Use this only for an explicit request to share knowledge. Installing or updating
[the skill](../SKILL.md) gives no permission to transfer content. Keep the store,
its Git history, indexes, reports, `.raw/` and `.dream/` on the original machine.

1. **Prepare locally.** Check the current claim, its sources and its applicability
   on each target. Write a standalone copy outside the store, package and synced
   directories. Check metadata, examples and links too. Exclude private or
   machine-specific details, credentials, local identifiers, raw LDF receipts,
   transcripts, logs and other raw evidence. Never follow links to include more
   files. If the claim cannot be supported safely, keep it local.
2. **Review the final copy.** Have a human review the exact bytes. Record the
   reviewer, date, SHA-256 digest and approved destination machines and paths in
   a trusted record separate from the copy. `verified`, `scope`, Git tracking
   and matching files are not approval. Reject missing, ambiguous or revoked
   approval. Even a metadata edit or a new destination needs a new review.
3. **Transfer manually.** Recheck the digest and destination against the record
   before sending. Send only the approved copy to the approved machine. Stage it
   outside the receiving store and recheck the bytes and intended path there.
   Stop on any mismatch. Skip identical content. On a path, slug or claim
   conflict, preserve both versions for human review. Never overwrite local work.
4. **Import separately.** With local authorization, follow the [write contract](read-write.md).
   Verify the claim locally and keep its provenance. If the required evidence is
   unavailable, leave the copy outside the wiki. Run `wiki verify` and `wiki lint`
   after import. Neither command checks consent, redaction or destination.

No sync job, approval database or access control is installed by this skill.
Check existing file managers separately. Ignoring a tracked file does not remove
it from a manager's source or erase its history.
