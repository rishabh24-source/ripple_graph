import hashlib

from app.services.working_copy import (
    changes,
    delete_file,
    revert_file,
    run_git,
    write_file,
)


def prepared_root(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    run_git(root, "init", "--quiet", "--template=")
    (root / "code.py").write_bytes(b"one\r\n")
    run_git(root, "add", "--all")
    run_git(root, "-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "--quiet", "-m", "base")
    run_git(root, "update-ref", "refs/ripplegraph/baseline", "HEAD")
    return root


def test_write_concurrency_revert_and_structured_diff(tmp_path):
    root = prepared_root(tmp_path)
    before = hashlib.sha256(b"one\r\n").hexdigest()
    digest = write_file(root, "code.py", "two\r\n", before)
    assert digest == hashlib.sha256(b"two\r\n").hexdigest()
    assert (root / "code.py").read_bytes() == b"two\r\n"
    result = changes(root)
    assert result["files"] == [{"path": "code.py", "status": "M", "added": 1, "deleted": 1, "hunks": [{"old_start": 1, "old_count": 1, "new_start": 1, "new_count": 1, "header": ""}], "binary": False}]
    assert revert_file(root, "code.py") == "restored"
    assert (root / "code.py").read_bytes() == b"one\r\n"
    write_file(root, "new.py", "new\n", None)
    assert revert_file(root, "new.py") == "deleted"
    assert not (root / "new.py").exists()


def test_edit_rejects_unsafe_binary_and_stale_content(tmp_path):
    root = prepared_root(tmp_path)
    for path in ("../escape.py", "..\\escape.py", "C:escape.py", ".git/config"):
        try:
            write_file(root, path, "bad", None)
        except ValueError:
            pass
        else:
            raise AssertionError(path)
    try:
        write_file(root, "code.py", "bad\x00", None)
    except UnicodeError:
        pass
    else:
        raise AssertionError("NUL accepted")
    try:
        write_file(root, "code.py", "two", "0" * 64)
    except RuntimeError as error:
        assert str(error) == hashlib.sha256(b"one\r\n").hexdigest()
    else:
        raise AssertionError("stale write accepted")
    delete_file(root, "code.py")
    assert revert_file(root, "code.py") == "restored"