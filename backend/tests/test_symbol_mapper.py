from app.impact.symbol_mapper import map_changed_lines_to_symbols


def test_maps_changed_line_to_smallest_symbol():

    diff_result = {
        "files": [
            {
                "path": "payments.py",
                "added_lines": [3],
                "deleted_lines": [],
            }
        ]
    }

    index_data = {
        "symbols": [
            {
                "symbol_id": "payments.PaymentService",
                "name": "PaymentService",
                "qualified_name": "payments.PaymentService",
                "type": "class",
                "file": "payments.py",
                "start_line": 1,
                "end_line": 15,
            },
            {
                "symbol_id": "payments.PaymentService.validate",
                "name": "validate",
                "qualified_name": "payments.PaymentService.validate",
                "type": "method",
                "file": "payments.py",
                "start_line": 2,
                "end_line": 5,
            },
            {
                "symbol_id": "payments.PaymentService.process",
                "name": "process",
                "qualified_name": "payments.PaymentService.process",
                "type": "method",
                "file": "payments.py",
                "start_line": 7,
                "end_line": 12,
            },
        ]
    }

    result = map_changed_lines_to_symbols(
        diff_result,
        index_data,
    )

    assert result["changed_symbol_count"] == 1

    changed = result["changed_symbols"][0]

    assert changed["name"] == "validate"
    assert changed["changed_lines"] == [3]


def test_unmapped_module_level_change():

    diff_result = {
        "files": [
            {
                "path": "config.py",
                "added_lines": [1],
                "deleted_lines": [],
            }
        ]
    }

    index_data = {
        "symbols": []
    }

    result = map_changed_lines_to_symbols(
        diff_result,
        index_data,
    )

    assert result["changed_symbol_count"] == 0
    assert result["unmapped_change_count"] == 1


def test_deleted_lines_are_preserved():

    diff_result = {
        "files": [
            {
                "path": "payments.py",
                "added_lines": [],
                "deleted_lines": [5],
            }
        ]
    }

    index_data = {
        "symbols": []
    }

    result = map_changed_lines_to_symbols(
        diff_result,
        index_data,
    )

    assert result["unmapped_change_count"] == 1

    assert (
        result["unmapped_changes"][0]["change_type"]
        == "deleted"
    )