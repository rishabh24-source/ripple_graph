
import re


HUNK_PATTERN = re.compile(
    r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"
)


def parse_unified_diff(diff_text: str) -> dict:
    """
    Parse a unified Git diff.

    Tracks added and deleted line numbers separately,
    because they refer to different repository versions.
    """

    files = {}

    current_file = None
    old_line = 0
    new_line = 0

    for line in diff_text.splitlines():

        # Detect the new file path.
        if line.startswith("+++ "):

            path = line[4:].strip()

            if path == "/dev/null":
                current_file = None
                continue

            if path.startswith("b/"):
                path = path[2:]

            current_file = path

            files.setdefault(
                current_file,
                {
                    "path": current_file,
                    "added_lines": [],
                    "deleted_lines": [],
                    "hunks": [],
                },
            )

            continue

        # Detect a new diff hunk.
        match = HUNK_PATTERN.match(line)

        if match:

            old_start = int(match.group(1))
            old_count = int(match.group(2) or 1)

            new_start = int(match.group(3))
            new_count = int(match.group(4) or 1)

            old_line = old_start
            new_line = new_start

            if current_file:
                files[current_file]["hunks"].append({
                    "old_start": old_start,
                    "old_count": old_count,
                    "new_start": new_start,
                    "new_count": new_count,
                })

            continue

        if not current_file:
            continue

        # Ignore diff metadata.
        if line.startswith("\\"):
            continue

        if line.startswith("+"):
            files[current_file]["added_lines"].append(
                new_line
            )
            new_line += 1

        elif line.startswith("-"):
            files[current_file]["deleted_lines"].append(
                old_line
            )
            old_line += 1

        elif line.startswith(" "):
            old_line += 1
            new_line += 1

    # Add summary information.
    result = []

    for file_data in files.values():

        added = file_data["added_lines"]
        deleted = file_data["deleted_lines"]

        file_data["summary"] = {
            "added_lines": len(added),
            "deleted_lines": len(deleted),
            "total_changed_lines": (
                len(added) + len(deleted)
            ),
        }

        result.append(file_data)

    return {
        "files_changed": len(result),
        "files": result,
        "summary": {
            "added_lines": sum(
                len(item["added_lines"])
                for item in result
            ),
            "deleted_lines": sum(
                len(item["deleted_lines"])
                for item in result
            ),
        },
    }
