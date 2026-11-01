
def map_changed_lines_to_symbols(
    diff_result: dict,
    index_data: dict,
) -> dict:
    """
    Map added lines from a Git diff to the smallest
    enclosing Python symbol in the current AST index.

    Deleted lines are retained as evidence but cannot
    reliably be mapped using the current snapshot alone.
    """

    symbols = index_data.get("symbols", [])

    # Group symbols by their source file.
    symbols_by_file = {}

    for symbol in symbols:
        file_path = symbol.get("file")
        start_line = symbol.get("start_line")
        end_line = symbol.get("end_line")

        if not file_path or start_line is None or end_line is None:
            continue

        symbols_by_file.setdefault(file_path, []).append(symbol)

    changed_symbols = {}
    unmapped_changes = []

    for file_change in diff_result.get("files", []):

        file_path = file_change["path"]

        added_lines = file_change.get("added_lines", [])
        deleted_lines = file_change.get("deleted_lines", [])

        file_symbols = symbols_by_file.get(file_path, [])

        # Map added lines to their enclosing symbols.
        for line in added_lines:

            candidates = []
            for symbol in file_symbols:
                is_inside_symbol = (
                    symbol["start_line"] <= line <= symbol["end_line"]
                )

                is_adjacent_to_function = (
                    symbol["type"] in {"function", "method"}
                    and line == symbol["start_line"] - 1
                )

                if is_inside_symbol or is_adjacent_to_function:
                    candidates.append(symbol)

            if not candidates:
                unmapped_changes.append({
                    "file": file_path,
                    "line": line,
                    "change_type": "added",
                    "reason": "No enclosing symbol found",
                })
                continue

            # Choose the smallest enclosing symbol.
            # This favours a method or nested function over
            # its enclosing class or function.
            selected_symbol = min(
                candidates,
                key=lambda symbol: (
                    symbol["end_line"] - symbol["start_line"],
                    0 if symbol.get("type") in (
                        "function",
                        "async_function",
                        "method",
                        "async_method",
                        "nested_function",
                    ) else 1,
                ),
            )

            symbol_id = selected_symbol["symbol_id"]

            if symbol_id not in changed_symbols:
                changed_symbols[symbol_id] = {
                    "symbol_id": symbol_id,
                    "name": selected_symbol.get("name"),
                    "qualified_name": selected_symbol.get(
                        "qualified_name"
                    ),
                    "type": selected_symbol.get("type"),
                    "file": file_path,
                    "start_line": selected_symbol["start_line"],
                    "end_line": selected_symbol["end_line"],
                    "changed_lines": [],
                    "change_types": [],
                }

            changed_symbols[symbol_id]["changed_lines"].append(
                line
            )

            if "added" not in changed_symbols[symbol_id]["change_types"]:
                changed_symbols[symbol_id]["change_types"].append(
                    "added"
                )

        # Deletions refer to the old snapshot. We cannot
        # safely map them to current symbols yet.
        for line_number in deleted_lines:
            unmapped_changes.append({
                "file": file_path,
                "line": line_number,
                "change_type": "deleted",
                "reason": (
                    "Deleted lines require the base repository snapshot"
                ),
            })

    results = list(changed_symbols.values())

    for symbol in results:
        symbol["changed_lines"] = sorted(
            set(symbol["changed_lines"])
        )

    return {
        "changed_symbols": results,
        "changed_symbol_count": len(results),
        "unmapped_changes": unmapped_changes,
        "unmapped_change_count": len(unmapped_changes),
    }
