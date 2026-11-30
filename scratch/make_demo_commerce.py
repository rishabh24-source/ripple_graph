"""Generate a rich multi-module Python demo project ZIP for testing all RippleGraph features."""

from __future__ import annotations

import zipfile
from pathlib import Path

OUT_ZIP = Path(__file__).resolve().parent / "ripplegraph-demo-commerce.zip"

FILES: dict[str, str] = {
    "README.md": """# RippleGraph Demo Commerce

A realistic multi-module Python e-commerce project for testing every RippleGraph feature:

1. **ZIP Upload & Indexing**: 18 files across `commerce/` and `tests/`.
2. **Dependency Graph**: Multi-hop call chains (`api_handlers -> orders -> checkout -> pricing -> tax`), class inheritance (`StripeGateway -> PaymentGateway`), and imports.
3. **One-Click "Run Impacted Tests"**:
   - Edit `commerce/pricing.py::calculate_total` (e.g., change tax or rounding) -> impacted tests include `test_quote`, `test_create_order`, `test_handle_checkout_request`, `test_calculate_total`.
   - Click **▶ Run Impacted Tests** to see live green checkmarks or red failures!
4. **High/Critical Risk (Untested Path)**:
   - Edit `commerce/analytics.py::record_order_metric` or `commerce/tax.py::get_tax_rate` to see risk score jump when untested callers are affected.
5. **AI Advisor & Hidden Dependencies**:
   - Edit `commerce/pricing.py::apply_promo_discount` — `commerce/loyalty.py::apply_loyalty_discount` shares domain vocabulary without a static call edge.
6. **RippleGraph CLI**:
   - Extract this ZIP, initialize git (`git init && git add . && git commit -m init`), edit a file, and run:
     `git diff | ripplegraph analyze`
""",
    "commerce/__init__.py": '"""Demo e-commerce package for RippleGraph."""\n',
    "commerce/models.py": """from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Money:
    amount: float
    currency: str = "USD"


@dataclass
class LineItem:
    sku: str
    quantity: int
    unit_price: float


@dataclass
class Customer:
    customer_id: str
    email: str
    tier: str = "standard"


@dataclass
class Coupon:
    code: str
    percent_off: float
    active: bool = True


@dataclass
class Order:
    order_id: str
    customer_id: str
    items: list[LineItem] = field(default_factory=list)
    total: float = 0.0
    status: str = "pending"
""",
    "commerce/tax.py": """\"\"\"Regional tax rate lookup and calculation.\"\"\"

TAX_RATES: dict[str, float] = {
    "US": 0.08,
    "CA": 0.13,
    "UK": 0.20,
    "DE": 0.19,
}


def get_tax_rate(region: str = "US") -> float:
    return TAX_RATES.get(region.upper(), 0.10)


def compute_tax_amount(subtotal: float, region: str = "US") -> float:
    rate = get_tax_rate(region)
    return round(subtotal * rate, 2)
""",
    "commerce/pricing.py": """\"\"\"Core pricing, tax, and promotional discount calculations.\"\"\"

from commerce.models import Coupon, LineItem
from commerce.tax import compute_tax_amount


def calculate_subtotal(items: list[LineItem]) -> float:
    return round(sum(item.quantity * item.unit_price for item in items), 2)


def apply_promo_discount(subtotal: float, coupon: Coupon | None = None) -> float:
    if coupon is None or not coupon.active:
        return subtotal
    discount = subtotal * (coupon.percent_off / 100.0)
    return round(max(0.0, subtotal - discount), 2)


def apply_tax(subtotal: float, region: str = "US") -> float:
    tax = compute_tax_amount(subtotal, region=region)
    return round(subtotal + tax, 2)


def calculate_total(
    amount: float,
    region: str = "US",
    coupon: Coupon | None = None,
) -> float:
    discounted = apply_promo_discount(amount, coupon=coupon)
    return apply_tax(discounted, region=region)
""",
    "commerce/loyalty.py": """\"\"\"Customer loyalty points and tier discount helpers (semantic neighbor to pricing).\"\"\"


def calculate_loyalty_points(order_total: float, tier: str = "standard") -> int:
    multiplier = 2 if tier == "vip" else 1
    return int(order_total) * multiplier


def apply_loyalty_discount(subtotal: float, points: int) -> float:
    \"\"\"Redeem loyalty points for a promotional discount on checkout subtotal.\"\"\"
    redeem_dollars = min(subtotal * 0.25, points * 0.01)
    return round(max(0.0, subtotal - redeem_dollars), 2)
""",
    "commerce/inventory.py": """\"\"\"In-memory inventory reservation helpers.\"\"\"

DEFAULT_STOCK: dict[str, int] = {
    "SKU-WIDGET": 50,
    "SKU-GADGET": 25,
    "SKU-CABLE": 100,
}


def check_stock(sku: str, quantity: int, stock: dict[str, int] | None = None) -> bool:
    catalog = stock if stock is not None else DEFAULT_STOCK
    return catalog.get(sku, 0) >= quantity


def reserve_items(sku: str, quantity: int, stock: dict[str, int] | None = None) -> int:
    catalog = stock if stock is not None else DEFAULT_STOCK
    if not check_stock(sku, quantity, catalog):
        raise ValueError(f"Insufficient stock for {sku}")
    catalog[sku] = catalog.get(sku, 0) - quantity
    return catalog[sku]


def release_items(sku: str, quantity: int, stock: dict[str, int] | None = None) -> int:
    catalog = stock if stock is not None else DEFAULT_STOCK
    catalog[sku] = catalog.get(sku, 0) + quantity
    return catalog[sku]
""",
    "commerce/payments.py": """\"\"\"Payment gateway abstractions and charge/refund operations.\"\"\"


class PaymentGateway:
    def charge(self, customer_id: str, amount: float) -> dict[str, object]:
        raise NotImplementedError

    def refund(self, transaction_id: str, amount: float) -> dict[str, object]:
        raise NotImplementedError


class StripeGateway(PaymentGateway):
    def charge(self, customer_id: str, amount: float) -> dict[str, object]:
        if amount <= 0:
            raise ValueError("Charge amount must be positive")
        return {"status": "charged", "customer_id": customer_id, "amount": round(amount, 2)}

    def refund(self, transaction_id: str, amount: float) -> dict[str, object]:
        if amount <= 0:
            raise ValueError("Refund amount must be positive")
        return {"status": "refunded", "transaction_id": transaction_id, "amount": round(amount, 2)}


def charge_customer(customer_id: str, amount: float, gateway: PaymentGateway | None = None) -> dict[str, object]:
    gw = gateway or StripeGateway()
    return gw.charge(customer_id, amount)


def refund_payment(transaction_id: str, amount: float, gateway: PaymentGateway | None = None) -> dict[str, object]:
    gw = gateway or StripeGateway()
    return gw.refund(transaction_id, amount)
""",
    "commerce/notifications.py": """\"\"\"Customer order and refund notification formatters.\"\"\"


def send_order_confirmation(email: str, order_id: str, total: float) -> dict[str, str]:
    return {
        "to": email,
        "subject": f"Order {order_id} confirmed",
        "body": f"Thank you for your order {order_id}. Total charged: ${total:.2f}.",
    }


def send_refund_notice(email: str, order_id: str, amount: float) -> dict[str, str]:
    return {
        "to": email,
        "subject": f"Refund processed for {order_id}",
        "body": f"A refund of ${amount:.2f} has been issued.",
    }
""",
    "commerce/analytics.py": """\"\"\"Lightweight order metrics (intentionally untested downstream consumer).\"\"\"

METRICS_LOG: list[dict[str, object]] = []


def record_order_metric(order_id: str, total: float, region: str = "US") -> dict[str, object]:
    entry = {"order_id": order_id, "total": total, "region": region}
    METRICS_LOG.append(entry)
    return entry


def compute_daily_revenue(entries: list[dict[str, object]] | None = None) -> float:
    records = entries if entries is not None else METRICS_LOG
    return round(sum(float(item["total"]) for item in records), 2)
""",
    "commerce/checkout.py": """\"\"\"Cart validation and quote calculation.\"\"\"

from commerce.inventory import check_stock
from commerce.models import Coupon, LineItem
from commerce.pricing import calculate_subtotal, calculate_total


def validate_cart(items: list[LineItem], stock: dict[str, int] | None = None) -> bool:
    if not items:
        return False
    return all(check_stock(item.sku, item.quantity, stock=stock) for item in items)


def get_quote(
    amount: float,
    region: str = "US",
    coupon: Coupon | None = None,
) -> float:
    return calculate_total(amount, region=region, coupon=coupon)


def prepare_checkout(
    items: list[LineItem],
    region: str = "US",
    coupon: Coupon | None = None,
) -> float:
    subtotal = calculate_subtotal(items)
    return get_quote(subtotal, region=region, coupon=coupon)
""",
    "commerce/orders.py": """\"\"\"Order lifecycle orchestration.\"\"\"

from commerce.analytics import record_order_metric
from commerce.checkout import get_quote
from commerce.inventory import release_items, reserve_items
from commerce.models import Coupon, Customer, LineItem, Order
from commerce.notifications import send_order_confirmation, send_refund_notice
from commerce.payments import charge_customer, refund_payment


def create_order(
    customer: Customer,
    items: list[LineItem],
    region: str = "US",
    coupon: Coupon | None = None,
    stock: dict[str, int] | None = None,
) -> Order:
    subtotal = sum(item.quantity * item.unit_price for item in items)
    total = get_quote(subtotal, region=region, coupon=coupon)
    for item in items:
        reserve_items(item.sku, item.quantity, stock=stock)
    charge_customer(customer.customer_id, total)
    order = Order(
        order_id=f"ORD-{customer.customer_id}",
        customer_id=customer.customer_id,
        items=items,
        total=total,
        status="confirmed",
    )
    record_order_metric(order.order_id, total, region=region)
    send_order_confirmation(customer.email, order.order_id, total)
    return order


def cancel_order(
    order: Order,
    customer_email: str,
    stock: dict[str, int] | None = None,
) -> Order:
    for item in order.items:
        release_items(item.sku, item.quantity, stock=stock)
    refund_payment(order.order_id, order.total)
    send_refund_notice(customer_email, order.order_id, order.total)
    order.status = "cancelled"
    return order


def fulfill_order(order: Order) -> Order:
    order.status = "fulfilled"
    return order
""",
    "commerce/api_handlers.py": """\"\"\"Top-level HTTP-style request handlers.\"\"\"

from commerce.models import Customer, LineItem
from commerce.orders import cancel_order, create_order


def handle_checkout_request(payload: dict[str, object]) -> dict[str, object]:
    customer = Customer(
        customer_id=str(payload["customer_id"]),
        email=str(payload["email"]),
    )
    raw_items = payload.get("items", [])
    items = [
        LineItem(
            sku=str(entry["sku"]),
            quantity=int(entry["quantity"]),
            unit_price=float(entry["unit_price"]),
        )
        for entry in raw_items  # type: ignore[union-attr]
    ]
    region = str(payload.get("region", "US"))
    order = create_order(customer, items, region=region)
    return {"order_id": order.order_id, "total": order.total, "status": order.status}


def handle_refund_request(order_id: str, total: float, email: str) -> dict[str, object]:
    from commerce.models import Order

    order = Order(order_id=order_id, customer_id="cust-1", total=total, status="confirmed")
    updated = cancel_order(order, customer_email=email)
    return {"order_id": updated.order_id, "status": updated.status}


def handle_health_check() -> dict[str, str]:
    return {"status": "ok"}
""",
    "tests/__init__.py": "",
    "tests/test_pricing.py": """from commerce.models import Coupon, LineItem
from commerce.pricing import apply_promo_discount, calculate_subtotal, calculate_total


def test_calculate_total():
    total = calculate_total(100.0, region="US")
    assert total == 108.0


def test_apply_promo_discount():
    coupon = Coupon(code="SAVE10", percent_off=10.0, active=True)
    assert apply_promo_discount(200.0, coupon=coupon) == 180.0
    assert calculate_subtotal([LineItem("SKU-WIDGET", 2, 15.0)]) == 30.0
""",
    "tests/test_checkout.py": """from commerce.checkout import get_quote, prepare_checkout
from commerce.models import Customer, LineItem
from commerce.orders import cancel_order, create_order


def test_quote():
    assert get_quote(100.0, region="US") == 108.0


def test_create_order():
    stock = {"SKU-WIDGET": 10}
    customer = Customer(customer_id="c1", email="alice@example.com")
    items = [LineItem(sku="SKU-WIDGET", quantity=2, unit_price=50.0)]
    order = create_order(customer, items, region="US", stock=stock)
    assert order.status == "confirmed"
    assert order.total == 108.0
    assert stock["SKU-WIDGET"] == 8


def test_cancel_order():
    stock = {"SKU-WIDGET": 5}
    customer = Customer(customer_id="c2", email="bob@example.com")
    items = [LineItem(sku="SKU-WIDGET", quantity=1, unit_price=40.0)]
    order = create_order(customer, items, region="US", stock=stock)
    cancelled = cancel_order(order, customer.email, stock=stock)
    assert cancelled.status == "cancelled"
    assert stock["SKU-WIDGET"] == 5


def test_prepare_checkout():
    items = [LineItem(sku="SKU-CABLE", quantity=4, unit_price=25.0)]
    assert prepare_checkout(items, region="US") == 108.0
""",
    "tests/test_payments.py": """from commerce.payments import charge_customer, refund_payment


def test_charge_customer():
    res = charge_customer("c1", 49.99)
    assert res["status"] == "charged"
    assert res["amount"] == 49.99


def test_refund_payment():
    res = refund_payment("ORD-1", 49.99)
    assert res["status"] == "refunded"
""",
    "tests/test_api_handlers.py": """from commerce.api_handlers import handle_checkout_request, handle_health_check


def test_handle_checkout_request():
    resp = handle_checkout_request(
        {
            "customer_id": "c99",
            "email": "demo@example.com",
            "region": "US",
            "items": [{"sku": "SKU-CABLE", "quantity": 2, "unit_price": 50.0}],
        }
    )
    assert resp["status"] == "confirmed"
    assert resp["total"] == 108.0


def test_handle_health_check():
    assert handle_health_check() == {"status": "ok"}
""",
}

OUT_ZIP.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
    for rel_path, content in sorted(FILES.items()):
        zf.writestr(rel_path, content)

print(f"Created {OUT_ZIP} with {len(FILES)} files ({OUT_ZIP.stat().st_size} bytes)")
