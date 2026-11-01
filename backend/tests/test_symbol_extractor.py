
import ast

from app.indexing.symbol_extractor import extract_symbols


def test_function_extraction():

    source = """
def calculate_total(price, quantity):
    return price * quantity
"""

    tree = ast.parse(source)

    result = extract_symbols(
        tree,
        "billing.py",
        source
    )

    assert len(result["symbols"]) == 1

    function = result["symbols"][0]

    assert function["name"] == "calculate_total"
    assert function["type"] == "function"
    assert function["start_line"] == 2


def test_class_and_method_extraction():

    source = """
class PaymentService:

    def process_payment(self, order):
        return True
"""

    tree = ast.parse(source)

    result = extract_symbols(
        tree,
        "payment.py",
        source
    )

    assert len(result["symbols"]) == 2

    assert result["symbols"][0]["type"] == "class"
    assert result["symbols"][1]["type"] == "method"


def test_call_extraction():

    source = """
def process_order(order):
    validate_order(order)

def validate_order(order):
    return True
"""

    tree = ast.parse(source)

    result = extract_symbols(
        tree,
        "orders.py",
        source
    )

    assert len(result["calls"]) == 1

    assert result["calls"][0]["caller"].endswith(
        "process_order"
    )

    assert result["calls"][0]["callee"] == "validate_order"
