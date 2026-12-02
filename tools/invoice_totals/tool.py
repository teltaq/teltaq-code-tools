from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def execute(input, context):
    """Totals for invoice lines, with a discount and tax per line, in exact decimal arithmetic."""
    default_rate = Decimal(str(input.get("tax_rate", 0)))
    lines = []
    subtotal = discount_total = tax_total = Decimal(0)
    for i, item in enumerate(input["lines"], start=1):
        quantity = Decimal(str(item.get("quantity", 1)))
        price = Decimal(str(item["unit_price"]))
        if quantity < 0 or price < 0:
            raise ValueError(f"line {i}: quantity and unit_price can't be negative")
        gross = money(quantity * price)
        discount = money(gross * Decimal(str(item.get("discount_percent", 0))) / 100)
        net = gross - discount
        rate = Decimal(str(item["tax_rate"])) if "tax_rate" in item else default_rate
        tax = money(net * rate / 100)
        lines.append({"description": item.get("description", f"Line {i}"), "net": float(net), "tax": float(tax),
                      "total": float(net + tax)})
        subtotal += gross
        discount_total += discount
        tax_total += tax
    net_total = subtotal - discount_total
    return {
        "currency": input.get("currency", ""),
        "lines": lines,
        "subtotal": float(subtotal),
        "discount": float(discount_total),
        "net": float(net_total),
        "tax": float(tax_total),
        "total": float(net_total + tax_total),
    }
