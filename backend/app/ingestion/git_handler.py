
import subprocess

from pathlib import Path
from urllib.parse import urlparse


def validate_git_url(repository_url: str) -> None:
    parsed = urlparse(repository_url)

    if parsed.scheme != "https":
        raise ValueError("Only HTTPS Git URLs are supported")

    if not parsed.hostname:
        raise ValueError("Invalid Git repository URL")

    if parsed.username or parsed.password:
        raise ValueError("Credentials must not be embedded in repository URLs")


def clone_repository(
    repository_url: str,
    destination: Path
) -> Path:

    validate_git_url(repository_url)

    destination = destination.resolve()

    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Destination directory is not empty")

    destination.parent.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        [
            "git",
            "clone",
            "--depth", "1",
            "--no-recurse-submodules",
            "--",
            repository_url,
            str(destination)
        ],
        capture_output=True,
        text=True,
        timeout=120,
        shell=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Git clone failed: {result.stderr[-2000:]}"
        )

    return destination
