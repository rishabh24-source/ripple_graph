import os
import subprocess

import pytest

from app.services.working_copy import (
    BASELINE_REF,
    ensure_working_copy,
    preview_file,
    run_git,
    tree_fingerprint,
)


def test_snapshot_preserves_git_head_without_importing_local_config(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    run_git(source, "init", "--template=")
    run_git(source, "config", "user.name", "Original Author")
    run_git(source, "config", "user.email", "author@example.test")
    (source / "app.py").write_bytes(b"print('committed')")
    run_git(source, "add", "--all")
    run_git(source, "commit", "-m", "existing commit")
    run_git(source, "pack-refs", "--all")
    head = run_git(source, "rev-parse", "HEAD")
    (source / "app.py").write_bytes(b"print('uncommitted')")

    target = ensure_working_copy(source, tmp_path / "working")

    assert run_git(target, "rev-parse", BASELINE_REF) == head
    assert b"Original Author" not in (target / ".git" / "config").read_bytes()
    assert preview_file(target, "app.py") == "print('uncommitted')"


def test_preview_blocks_symlink_outside_working_copy(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.py").write_bytes(b"pass")
    link = source / "link"
    if os.name == "nt":
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
            check=True, capture_output=True,
        )
    else:
        link.symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="Invalid file path"):
        preview_file(source, "link/private.py")


def test_tree_fingerprint_is_stable_and_tracks_all_working_tree_changes(tmp_path):
    root = tmp_path / "working"
    root.mkdir()
    run_git(root, "init", "--template=")
    (root / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    (root / "tracked.py").write_text("one\n", encoding="utf-8")
    run_git(root, "add", "--all")

    original = tree_fingerprint(root)
    assert tree_fingerprint(root) == original
    (root / "ignored.txt").write_text("ignored", encoding="utf-8")
    assert tree_fingerprint(root) == original

    (root / "tracked.py").write_text("two\n", encoding="utf-8")
    edited = tree_fingerprint(root)
    assert edited != original
    (root / "tracked.py").rename(root / "renamed.py")
    renamed = tree_fingerprint(root)
    assert renamed != edited
    (root / "renamed.py").unlink()
    assert tree_fingerprint(root) != renamed
