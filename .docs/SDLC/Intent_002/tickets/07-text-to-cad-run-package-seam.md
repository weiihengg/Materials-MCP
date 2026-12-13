# 07: `text-to-cad` Run Package Seam & STEP/Preview Validation Tests

**What to build:** Implement the secondary `text-to-cad` runner that writes a reproducible script/log, `geometry.step`, `metadata.json` (with Semantic Faces and part count), and `preview.png` into `YYYYMMDD_NNN_<object_slug>`, plus unit tests validating the exported STEP solid and preview image.

**Blocked by:** 01 (Semantic Run Package Naming), 06 (Install & Smoke-Test `earthtojake/text-to-cad`)

**Status:** ready-for-agent

- [ ] Secondary CAD runner writes reproducible script/log, `geometry.step`, `metadata.json`, and `preview.png` into `YYYYMMDD_NNN_<object_slug>`.
- [ ] `metadata.json` records CAD backend (`text-to-cad`), overall bounding dimensions, part count, and Semantic Faces.
- [ ] Unit tests validate that `geometry.step` is a non-empty valid solid/assembly and `preview.png` renders offscreen without errors.
