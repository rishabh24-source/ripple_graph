import hashlib
import io
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import tokenize
from collections import defaultdict
from pathlib import Path, PureWindowsPath

from app.config import settings
from app.ingestion.file_discovery import EXCLUDED_DIRECTORIES, EXCLUDED_FILES

BASELINE_REF = "refs/ripplegraph/baseline"
MAX_PREVIEW_BYTES = 1024 * 1024
MAX_DIFF_BYTES = 5 * 1024 * 1024
IGNORED_NAMES = EXCLUDED_DIRECTORIES | {name.casefold() for name in EXCLUDED_FILES}
LANGUAGES = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".json": "json",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".xml": "xml",
    ".sh": "shell",
    ".sql": "sql",
    ".toml": "ini",
}
_PROJECT_LOCKS: defaultdict[str, threading.RLock] = defaultdict(threading.RLock)


def project_lock(project_id: str) -> threading.RLock:
    """Return the process-local lock because git's index cannot be concurrently mutated."""
    return _PROJECT_LOCKS[project_id]


def is_ignored(name: str) -> bool:
    return name.casefold() in IGNORED_NAMES


def is_junction(path: Path) -> bool:
    if os.name != "nt":
        return False
    try:
        return path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    except FileNotFoundError:
        return False


def language_for(path: str) -> str:
    return LANGUAGES.get(Path(path).suffix.lower(), "plaintext")


def run_git(
    root: Path, *arguments: str, allow_exit_codes: frozenset[int] = frozenset({0})
) -> bytes:
    git = shutil.which("git")
    if not git:
        raise FileNotFoundError("Git is required to work with project snapshots")

    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ATTR_NOSYSTEM="1",
        GIT_CEILING_DIRECTORIES=str(root),
        GIT_TERMINAL_PROMPT="0",
        GIT_OPTIONAL_LOCKS="0",
    )
    try:
        result = subprocess.run(
            [str(Path(git).absolute()), "-c", "core.hooksPath=" + os.devnull, *arguments],
            cwd=root,
            env=env,
            capture_output=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"Git {arguments[0]} timed out") from error
    if result.returncode not in allow_exit_codes:
        message = result.stderr.decode("utf-8", errors="replace").strip()[-1000:]
        raise ValueError(f"Git {arguments[0]} failed: {message}")
    return result.stdout


def copy_git_history(source: Path, staging: Path):
    # Import repository data without importing hooks, local config, or alternates.
    if source.is_symlink() or is_junction(source) or not source.is_dir():
        raise ValueError("Expected a standalone .git directory")

    config = source / "config"
    formats = {}
    if config.is_file() and not config.is_symlink():
        raw = run_git(staging, "config", "--file", str(config), "--no-includes", "--null", "--list")
        for record in raw.split(b"\0"):
            key, _, value = record.partition(b"\n")
            if key in {b"extensions.objectformat", b"extensions.refstorage"}:
                formats[key] = value

    options = []
    if formats.get(b"extensions.objectformat") == b"sha256":
        options.append("--object-format=sha256")
    if formats.get(b"extensions.refstorage") == b"reftable":
        options.append("--ref-format=reftable")
    run_git(staging, "init", "--quiet", "--template=", *options)
    target = staging / ".git"

    def ignore_metadata(directory: str, names: list[str]) -> list[str]:
        folder = Path(directory)
        return [
            name
            for name in names
            if name == "info" or (folder / name).is_symlink() or is_junction(folder / name)
        ]

    for name in ("HEAD", "packed-refs", "shallow"):
        entry = source / name
        if entry.is_file() and not entry.is_symlink():
            shutil.copyfile(entry, target / name)
    for name in ("objects", "refs", "reftable"):
        entry = source / name
        if entry.is_dir() and not entry.is_symlink() and not is_junction(entry):
            shutil.copytree(entry, target / name, dirs_exist_ok=True, ignore=ignore_metadata)


def ensure_working_copy(source: Path, working: Path) -> Path:
    if working.is_symlink() or is_junction(working):
        raise ValueError("Expected a standalone working directory")
    if working.is_dir():
        return working

    def ignore_working_files(directory: str, names: list[str]) -> list[str]:
        return [name for name in names if is_ignored(name) or is_junction(Path(directory) / name)]

    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=working.parent) as temporary:
        staging = Path(temporary) / "working"
        shutil.copytree(source, staging, symlinks=True, ignore=ignore_working_files)
        source_git = source / ".git"
        if source_git.exists() or source_git.is_symlink():
            copy_git_history(source_git, staging)
            run_git(staging, "read-tree", "HEAD")
        else:
            run_git(staging, "init", "--quiet", "--template=")
            run_git(staging, "add", "--force", "--all")
            run_git(
                staging,
                "-c",
                "user.name=RippleGraph",
                "-c",
                "user.email=ripplegraph@localhost",
                "commit",
                "--quiet",
                "-m",
                "baseline",
            )

        baseline = run_git(staging, "rev-parse", "--verify", "HEAD^{commit}").strip()
        run_git(staging, "update-ref", BASELINE_REF, baseline.decode("ascii"))
        try:
            staging.rename(working)
        except OSError:
            if not working.is_dir():
                raise

    return working


def git_status(root: Path) -> dict[str, str]:
    fields = run_git(
        root,
        "diff",
        "--name-status",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        BASELINE_REF,
        "--",
    ).split(b"\0")
    statuses = {
        os.fsdecode(path): kind.decode("ascii") if kind in {b"A", b"D"} else "M"
        for kind, path in zip(fields[0:-1:2], fields[1:-1:2], strict=False)
    }
    for path in run_git(root, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0"):
        if path:
            name = os.fsdecode(path)
            statuses[name] = "M" if statuses.get(name) == "D" else "A"
    return statuses


def tree_fingerprint(root: Path) -> str:
    """Hash tracked and untracked working content without including ignored files."""
    tracked: dict[str, tuple[bytes, bytes]] = {}
    for record in run_git(root, "ls-files", "-s", "-z").split(b"\0"):
        if not record:
            continue
        metadata, path = record.split(b"\t", 1)
        mode, blob, _stage = metadata.split(b" ", 2)
        tracked[os.fsdecode(path)] = (mode, blob)

    untracked = {
        os.fsdecode(path)
        for path in run_git(root, "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
        if path
    }
    digest = hashlib.sha256()
    for relative in sorted(set(tracked) | untracked):
        path = root / relative
        digest.update(relative.encode("utf-8", errors="surrogateescape"))
        digest.update(b"\0")
        if relative in tracked:
            mode, blob = tracked[relative]
            digest.update(mode + b" " + blob + b"\0")
        else:
            digest.update(b"untracked\0")
        if path.is_file() and not path.is_symlink():
            file_digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    file_digest.update(chunk)
            digest.update(file_digest.digest())
        else:
            digest.update(b"deleted")
        digest.update(b"\0")
    return digest.hexdigest()


def project_tree(root: Path) -> list[dict]:
    statuses = git_status(root)
    directories: dict[str, list[dict]] = {"": []}

    def children_of(path: str) -> list[dict]:
        if path not in directories:
            parent, _, name = path.rpartition("/")
            children = []
            directories[path] = children
            children_of(parent).append(
                {
                    "name": name,
                    "path": path,
                    "type": "directory",
                    "children": children,
                }
            )
        return directories[path]

    def add_file(path: str, size: int | None, status: str | None):
        parent, _, name = path.rpartition("/")
        children_of(parent).append(
            {
                "name": name,
                "path": path,
                "type": "file",
                "language": language_for(path),
                "size": size,
                "git_status": status,
            }
        )

    def ignore_path_error(error: OSError):
        if not isinstance(error, FileNotFoundError):
            raise error

    for directory, subdirectories, files in os.walk(root, onerror=ignore_path_error):
        folder = Path(directory)
        subdirectories[:] = [
            name
            for name in subdirectories
            if not is_ignored(name)
            and not (folder / name).is_symlink()
            and not is_junction(folder / name)
        ]
        for name in subdirectories:
            children_of((folder / name).relative_to(root).as_posix())

        for name in files:
            file = folder / name
            if is_ignored(name) or file.is_symlink() or not file.is_file():
                continue
            path = file.relative_to(root).as_posix()
            try:
                size = file.stat().st_size
            except FileNotFoundError:
                continue
            add_file(path, size, statuses.pop(path, None))

    for path, status in statuses.items():
        if status == "D" and not any(is_ignored(part) for part in path.split("/")):
            if not (root / path).exists():
                add_file(path, None, "D")

    for children in directories.values():
        children.sort(
            key=lambda node: (node["type"] != "directory", node["name"].casefold(), node["name"])
        )

    return directories[""]


def preview_file(root: Path, path: str) -> str:
    file = validate_working_path(root, path, must_exist=True)
    with file.open("rb") as stream:
        data = stream.read(MAX_PREVIEW_BYTES + 1)
    if len(data) > MAX_PREVIEW_BYTES:
        raise OverflowError("File exceeds the 1 MiB preview limit")
    if b"\0" in data:
        raise UnicodeError("File is not supported text")
    encoding = "utf-8-sig"
    if file.suffix.lower() in {".py", ".pyi"}:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    with io.TextIOWrapper(io.BytesIO(data), encoding=encoding) as stream:
        return stream.read()


def validate_working_path(root: Path, path: str, *, must_exist: bool = False) -> Path:
    """Validate a relative path without resolving through symlink or junction parents."""
    relative = PureWindowsPath(path)
    if (
        not relative.parts
        or relative.anchor
        or ".." in relative.parts
        or any(":" in part or is_ignored(part) for part in relative.parts)
    ):
        raise ValueError("Invalid file path")

    root = root.resolve()
    file = root.joinpath(*relative.parts)
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or is_junction(current):
            raise ValueError("Invalid file path")
    resolved = file.resolve()
    if not resolved.is_relative_to(root) or any(is_ignored(part) for part in relative.parts):
        raise ValueError("Invalid file path")
    if must_exist and not file.is_file():
        raise FileNotFoundError("File not found")
    return file


def file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_file(root: Path, path: str, content: str, base_sha256: str | None) -> str:
    """Atomically write UTF-8 bytes; a temp file prevents partial user edits."""
    data = content.encode("utf-8")
    if b"\0" in data:
        raise UnicodeError("File is not supported text")
    if len(data) > settings.max_edit_bytes:
        raise OverflowError("File exceeds the configured edit limit")
    file = validate_working_path(root, path)
    current = file_sha256(file)
    if base_sha256 is not None and current != base_sha256:
        raise RuntimeError(current or "")
    file.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".ripple-edit-", dir=file.parent)
    try:
        with os.fdopen(handle, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, file)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise
    return hashlib.sha256(data).hexdigest()


def delete_file(root: Path, path: str) -> None:
    file = validate_working_path(root, path, must_exist=True)
    file.unlink()


def revert_file(root: Path, path: str) -> str:
    """Restore one path from the immutable baseline, or remove an added path."""
    file = validate_working_path(root, path)
    try:
        data = run_git(root, "show", f"{BASELINE_REF}:{path}")
    except ValueError:
        file.unlink(missing_ok=True)
        return "deleted"
    file.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".ripple-revert-", dir=file.parent)
    try:
        with os.fdopen(handle, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, file)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise
    return "restored"


def reset_baseline(root: Path) -> str:
    """Commit the current tree without touching HEAD, then advance RippleGraph's baseline ref."""
    run_git(root, "add", "--all", ".")
    tree = run_git(root, "write-tree").strip().decode("ascii")
    parent = run_git(root, "rev-parse", BASELINE_REF).strip().decode("ascii")
    commit = (
        run_git(
            root,
            "-c",
            "user.name=RippleGraph",
            "-c",
            "user.email=ripplegraph@localhost",
            "commit-tree",
            tree,
            "-p",
            parent,
            "-m",
            "ripplegraph baseline",
        )
        .strip()
        .decode("ascii")
    )
    run_git(root, "update-ref", BASELINE_REF, commit)
    return commit


def changes(root: Path) -> dict:
    """Produce deterministic, bounded unified diff metadata including untracked content."""
    status = git_status(root)
    files = []
    used = 0
    truncated = False
    for path in sorted(status):
        kind = status[path]
        args = (
            (
                "diff",
                "--no-index",
                "--no-renames",
                "--binary",
                "-U3",
                "--",
                "/dev/null",
                str(root / path),
            )
            if kind == "A"
            else ("diff", "--no-renames", "--binary", "-U3", BASELINE_REF, "--", path)
        )
        raw = run_git(root, *args, allow_exit_codes=frozenset({0, 1}))
        binary = b"Binary files" in raw or b"GIT binary patch" in raw
        hunks = []
        added = deleted = 0
        for line in raw.decode("utf-8", errors="replace").splitlines():
            if line.startswith("@@"):
                import re

                match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)", line)
                if match:
                    hunks.append(
                        {
                            "old_start": int(match[1]),
                            "old_count": int(match[2] or 1),
                            "new_start": int(match[3]),
                            "new_count": int(match[4] or 1),
                            "header": match[5].strip(),
                        }
                    )
            elif line.startswith("+") and not line.startswith("+++"):
                added += 1
            elif line.startswith("-") and not line.startswith("---"):
                deleted += 1
        if used + len(raw) > MAX_DIFF_BYTES:
            truncated = True
            hunks = []
        else:
            used += len(raw)
        files.append(
            {
                "path": path,
                "status": kind,
                "added": 0 if binary else added,
                "deleted": 0 if binary else deleted,
                "hunks": hunks,
                "binary": binary,
            }
        )
    return {
        "files": files,
        "summary": {
            "files": len(files),
            "added": sum(item["added"] for item in files),
            "deleted": sum(item["deleted"] for item in files),
        },
        "fingerprint": tree_fingerprint(root),
        "truncated": truncated,
    }


def working_diff(root: Path) -> str:
    """Return the combined unified diff between the project baseline and working tree."""
    status = git_status(root)
    chunks: list[str] = []
    for path in sorted(status):
        kind = status[path]
        args = (
            (
                "diff",
                "--no-index",
                "--no-renames",
                "-U3",
                "--",
                "/dev/null",
                str(root / path),
            )
            if kind == "A"
            else ("diff", "--no-renames", "-U3", BASELINE_REF, "--", path)
        )
        raw = run_git(root, *args, allow_exit_codes=frozenset({0, 1}))
        text = raw.decode("utf-8", errors="replace").strip()
        if text:
            chunks.append(text)
    return "\n".join(chunks) + ("\n" if chunks else "")
