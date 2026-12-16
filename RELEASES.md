# Pinned releases for deployment

The administrator pins `applications.backup.source_revision` in IAC to one of
these commits. Each release is immutable; rollback = pin the previous one and
re-run the standard operation.

- **v1** `28ba2886bd874b7076fe850646f0776c0e037596` — initial read-only status UI.
- **v2** (this commit) — schema-2 `/api/status`, explicit empty-drive state,
  identity-mismatch flag, readiness vs drive-reported busy split, explicit
  collector-unreachable state. See Worknotes WP2 pilot report for the pin.

No release contains credentials or tape-control commands; POST is refused.
