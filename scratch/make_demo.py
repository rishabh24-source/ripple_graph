import zipfile
from pathlib import Path

out = Path("scratch/demo-shop.zip")
out.parent.mkdir(exist_ok=True)
files = {
    "pricing.py": (
        "def calculate_total(amount: float, tax: float = 0.1) -> float:\n"
        "    return amount * (1 + tax)\n"
    ),
    "checkout.py": (
        "from pricing import calculate_total\n\n"
        "def get_quote(amount: float) -> float:\n"
        "    return calculate_total(amount)\n"
    ),
    "orders.py": (
        "from checkout import get_quote\n\n"
        "def create_order(user: str, amount: float) -> dict:\n"
        "    total = get_quote(amount)\n"
        '    return {"user": user, "total": total}\n'
    ),
    "test_checkout.py": (
        "from checkout import get_quote\n"
        "from orders import create_order\n\n"
        "def test_quote():\n"
        "    assert get_quote(100) > 100\n\n"
        "def test_create_order():\n"
        '    order = create_order("alice", 50)\n'
        '    assert order["total"] > 50\n\n'
        "def test_unrelated():\n"
        "    assert 1 + 1 == 2\n"
    ),
}
with zipfile.ZipFile(out, "w") as zf:
    for name, content in files.items():
        zf.writestr(name, content)
print("CREATED", out.resolve())
