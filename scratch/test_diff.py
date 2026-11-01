import requests
import json

diff_content = """diff --git a/projects/Create_calculator_app/calculator.py b/projects/Create_calculator_app/calculator.py
index 1111111..2222222 100644
--- a/projects/Create_calculator_app/calculator.py
+++ b/projects/Create_calculator_app/calculator.py
@@ -17,2 +17,3 @@ def clear(entry):
     entry.delete(0, END)
+    entry.insert(0, "0")
"""

res = requests.post(
    "http://127.0.0.1:8000/api/v1/projects/410a5f37-e302-4691-bd72-dbeb247a8b63/analyze-diff",
    json={"diff": diff_content, "max_depth": 3}
)

print("Status:", res.status_code)
if res.ok:
    data = res.json()
    print("Changed symbols:", [s["name"] for s in data.get("changed_symbols", [])])
    print("Impacts count:", len(data.get("impacts", [])))
    for imp in data.get("impacts", []):
        print(f"  [{imp['impact_type']}] {imp['name']} ({imp['file']}) hop={imp['hop_distance']}")
else:
    print(res.text)

