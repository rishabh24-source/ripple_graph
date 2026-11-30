import socket
import stat
import zipfile
from types import SimpleNamespace

import pytest

from app.ingestion import git_handler
from app.ingestion.zip_handler import extract_zip


@pytest.mark.parametrize("blocked_ip", ["10.1.2.3", "127.0.0.1", "::1", "::ffff:192.168.0.1"])
def test_clone_rejects_host_if_any_dns_answer_is_non_public(tmp_path, monkeypatch, blocked_ip):
    monkeypatch.setattr(
        git_handler.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (None, None, None, "", ("8.8.8.8", 443)),
            (None, None, None, "", (blocked_ip, 443)),
        ],
    )
    monkeypatch.setattr(
        git_handler.subprocess, "run", lambda *args, **kwargs: pytest.fail("Git was launched")
    )

    with pytest.raises(ValueError, match="public IP"):
        git_handler.clone_repository("https://repo.example.test/project.git", tmp_path / "repo")


def test_clone_rejects_unresolvable_host(tmp_path, monkeypatch):
    def fail_resolution(*args, **kwargs):
        raise socket.gaierror("no DNS record")

    monkeypatch.setattr(git_handler.socket, "getaddrinfo", fail_resolution)
    with pytest.raises(ValueError, match="Could not resolve"):
        git_handler.clone_repository("https://repo.example.test/project.git", tmp_path / "repo")


def test_public_clone_uses_checked_addresses(tmp_path, monkeypatch):
    def resolve(host, port, *, type):
        assert (host, port, type) == ("repo.example.test", 8443, socket.SOCK_STREAM)
        return [(socket.AF_INET, type, 0, "", ("8.8.8.8", port))]

    def run(command, **kwargs):
        assert "http.curloptResolve=repo.example.test:8443:8.8.8.8" in command
        assert "http.followRedirects=false" in command
        assert "http.proxy=" in command
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(git_handler.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(git_handler.subprocess, "run", run)
    destination = tmp_path / "repo"
    assert git_handler.clone_repository(
        "https://repo.example.test:8443/project.git", destination
    ) == destination


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("../outside.py", "Path traversal"),
        ("folder/../inside.py", "Path traversal"),
        ("link.py", "Symbolic links"),
    ],
)
def test_zip_rejects_unsafe_entries_before_extracting(tmp_path, entry, message):
    archive_path = tmp_path / "repo.zip"
    member = zipfile.ZipInfo(entry)
    if entry == "link.py":
        member.create_system = 3
        member.external_attr = (stat.S_IFLNK | 0o777) << 16

    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("normal.py", "pass")
        archive.writestr(member, "target.py")

    destination = tmp_path / "repo"
    with pytest.raises(ValueError, match=message):
        extract_zip(archive_path, destination)

    assert not list(destination.iterdir())
    assert not (tmp_path / "outside.py").exists()
