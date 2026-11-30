import os
import subprocess

import pytest

from app.services.working_copy import BASELINE_REF, ensure_working_copy, preview_file, run_git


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
