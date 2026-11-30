
import stat
import zipfile

from pathlib import Path

from app.config import settings


MAX_EXTRACTED_SIZE = 500 * 1024 * 1024
MAX_FILES = 10000
MAX_SINGLE_FILE_SIZE = 100 * 1024 * 1024


def extract_zip(archive_path: Path, destination: Path) -> Path:
    """
    Safely extract a ZIP archive.

    Returns the actual repository root.
    """

    archive_path = archive_path.resolve()
    destination = destination.resolve()

    if archive_path.stat().st_size > settings.max_upload_bytes:
        raise ValueError(f"ZIP archive exceeds {settings.max_upload_mb} MB limit")

    destination.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive_path, "r") as archive:

        entries = archive.infolist()

        if len(entries) > MAX_FILES:
            raise ValueError("ZIP contains too many files")

        total_size = 0
        validated_entries = []

        for entry in entries:

            member = Path(entry.filename)

            # Reject absolute paths and Windows drive paths.
            if member.is_absolute() or member.drive:
                raise ValueError("Unsafe path detected in ZIP")

            # Reject traversal and alternate path separators.
            if "\\" in entry.filename:
                raise ValueError("Invalid ZIP path")

            if ".." in member.parts:
                raise ValueError("Path traversal detected")

            if entry.flag_bits & 0x1:
                raise ValueError("Encrypted ZIP entries are not supported")

            if entry.file_size > MAX_SINGLE_FILE_SIZE:
                raise ValueError("ZIP contains an oversized file")

            total_size += entry.file_size

            if total_size > MAX_EXTRACTED_SIZE:
                raise ValueError("Extracted archive exceeds 500 MB")

            # Reject symbolic links.
            unix_mode = entry.external_attr >> 16

            if stat.S_ISLNK(unix_mode):
                raise ValueError("Symbolic links are not supported")

            target = (destination / entry.filename).resolve()

            if not target.is_relative_to(destination):
                raise ValueError("ZIP extraction escaped destination")

            validated_entries.append(entry)

        # Extract only after all entries have been validated.
        for entry in validated_entries:

            target = destination / entry.filename

            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)

            with archive.open(entry, "r") as source:
                with target.open("wb") as output:
                    while True:
                        chunk = source.read(1024 * 1024)

                        if not chunk:
                            break

                        output.write(chunk)

    # Handle ZIPs that contain one top-level project directory.
    children = list(destination.iterdir())

    if len(children) == 1 and children[0].is_dir():
        return children[0]

    return destination
