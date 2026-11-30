
import ipaddress
import os
import socket
import subprocess

from pathlib import Path
from urllib.parse import SplitResult, urlsplit


def validate_git_url(repository_url: str) -> tuple[SplitResult, list[str]]:
    parsed = urlsplit(repository_url)
    hostname = parsed.hostname

    if parsed.scheme != "https":
        raise ValueError("Only HTTPS Git URLs are supported")

    if not hostname or "%" in hostname or "\\" in repository_url or any(
        char.isspace() or ord(char) < 32 for char in repository_url
    ):
        raise ValueError("Invalid Git repository URL")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Credentials must not be embedded in repository URLs")

    port = parsed.port if parsed.port is not None else 443
    if port == 0:
        raise ValueError("Invalid Git repository port")

    try:
        records = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        raise ValueError("Could not resolve Git repository host") from error

    addresses = []
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        mapped = address.ipv4_mapped if isinstance(address, ipaddress.IPv6Address) else None
        effective_address = mapped or address
        if not effective_address.is_global or effective_address.is_multicast:
            raise ValueError("Git repository host must resolve only to public IP addresses")

        formatted = f"[{address}]" if address.version == 6 else str(address)
        if formatted not in addresses:
            addresses.append(formatted)

    if not addresses:
        raise ValueError("Could not resolve Git repository host")

    return parsed, addresses


def clone_repository(
    repository_url: str,
    destination: Path
) -> Path:

    parsed, addresses = validate_git_url(repository_url)

    destination = destination.resolve()

    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Destination directory is not empty")

    destination.parent.mkdir(parents=True, exist_ok=True)

    hostname = parsed.hostname
    port = parsed.port or 443
    # libcurl connects to the checked addresses while retaining the URL host for TLS.
    resolve_config = f"http.curloptResolve={hostname}:{port}:{','.join(addresses)}"
    environment = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith("GIT_")
    }
    environment.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CEILING_DIRECTORIES=str(destination.parent),
        GIT_TERMINAL_PROMPT="0",
    )

    result = subprocess.run(
        [
            "git",
            "-c", "http.followRedirects=false",
            "-c", "http.proxy=",
            "-c", resolve_config,
            "clone",
            "--depth", "1",
            "--no-recurse-submodules",
            "--",
            repository_url,
            str(destination)
        ],
        capture_output=True,
        cwd=destination.parent,
        env=environment,
        text=True,
        timeout=120,
        shell=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Git clone failed: {result.stderr[-2000:]}"
        )

    return destination
