
from app.impact.diff_parser import parse_unified_diff


def test_parse_unified_diff():

    diff = """\
diff --git a/payments.py b/payments.py
index 1234567..abcdefg 100644
--- a/payments.py
+++ b/payments.py
@@ -10,3 +10,4 @@
 def process_payment():
-    validate_card()
+    validate_card_v2()
+    log_transaction()
"""

    result = parse_unified_diff(diff)

    assert result["files_changed"] == 1

    file_data = result["files"][0]

    assert file_data["path"] == "payments.py"
    assert file_data["added_lines"] == [11, 12]
    assert file_data["deleted_lines"] == [11]

    assert file_data["summary"]["added_lines"] == 2
    assert file_data["summary"]["deleted_lines"] == 1
