# 01: Semantic Run Package Naming (`YYYYMMDD_NNN_<object_slug>`)

**What to build:** Every Run Package is created under `YYYYMMDD_NNN_<object_slug>` (e.g., `20261213_001_chair`) with a per-user daily sequential counter, sanitized object slug, and preserved `latest` symlink, backed by automated unit tests.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Path resolution accepts `object_name` and sanitizes it to a lowercase alphanumeric + underscore slug.
- [ ] Daily counter `NNN` increments sequentially (`001`, `002`, ...) scoped per user's runs directory for the current `YYYYMMDD` date.
- [ ] `latest` symlink updates to point to the newly created Run Package.
- [ ] Unit tests verify format, counter increment, slug sanitization, path-traversal rejection, and cleanup of temporary Run Packages.
