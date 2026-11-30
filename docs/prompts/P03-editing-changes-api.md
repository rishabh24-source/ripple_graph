# P03 - Editing and changes API

**Depends on:** P01. **Goal:** safe in-place editing of the working copy with a trustworthy diff.

## Context
`working_copy.py` already has `ensure_working_copy`, `BASELINE_REF`, `git_status`, `preview_file`
(path validation), `run_git`. Baseline is a git ref; the working tree is the editable copy.

## Requirements (all in `working_copy.py` + `api/changes.py`, router included in `main.py`)
1. `PUT /projects/{id}/file?path=` body `{content, base_sha256?}`: validate path with the SAME
   rules as `preview_file` (no traversal, absolute, drive letters, ignored dirs incl. `.git`,
   symlinks/junctions in any parent); text only (reject NUL); size <= `max_edit_mb`; write
   atomically (temp file in same dir, fsync, `os.replace`), preserving bytes (no newline
   translation); optimistic concurrency: if `base_sha256` given and file changed -> 409 with the
   current hash. Returns new sha256 and status. Creating new files (and parent dirs) allowed.
2. `DELETE /projects/{id}/file?path=`; `POST /projects/{id}/file/revert?path=` (restore from
   baseline; for added files delete them; for deleted files restore).
3. `GET /projects/{id}/changes`: unified diff vs baseline (all changed files incl. untracked and
   deleted; binary files flagged, no hunks), per-file `{path, status A|M|D, added, deleted,
   hunks:[{old_start,old_count,new_start,new_count,header}], binary}`, summary counts, and the
   tree fingerprint. Cap diff size with a `truncated` flag. Renames reported as D+A
   (`--no-renames`) because the engine detects renames itself (P05).
4. `POST /projects/{id}/baseline/reset` (current working tree becomes the new baseline; new
   commit via `commit-tree`, update the ref). `POST /projects/{id}/compare` with a second zip:
   the uploaded zip is treated as the CHANGED version compared with the project's baseline;
   return the same schema without mutating the project (scratch repo in a temp dir, fetch the
   baseline ref, copy extracted files, diff). Reuse `extract_zip`.
5. A per-project lock serialises git/index operations; no git lock-file races under concurrent
   requests. All git calls via `run_git`.
6. After any write/delete/revert/reset, bump the project's working fingerprint (P01) so cached
   indexes become stale automatically.

## Tests
Traversal (`../`, `..\\`, absolute, `C:`, `.git/config`, symlink/junction parent), oversize,
NUL bytes, binary file diff, CRLF preservation, concurrency 409, atomicity (simulate failure
between temp write and replace: original intact), delete->revert byte-identical, new file revert,
baseline reset empties changes, compare equals an independently computed `git diff --no-index`,
50 concurrent saves to different files all succeed, hunks match `git diff -U3`.

## Acceptance
Full suites green; OpenAPI shows all endpoints with schemas and examples.
