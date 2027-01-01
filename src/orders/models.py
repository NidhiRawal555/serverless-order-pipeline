from dataclasses import dataclass
from decimal import Decimal , InvalidOperation
from typing import Any

class ValidationError(ValueError) :
    pass

@dataclass(frozen = True)
class OrderItem:
    sku : str
    quantity: int
    unit_price: Decimal

@dataclass(frozen = True)
class Order:
    order_id:int
    customer_id :int
    items:tuple
    total:Decimal

    def to_dict(self) -> dict: 

        return{

            "order_id" : self.order_id,
            "customer_id" : self.customer_id,
            "items":[ {"sku": i.sku, "quantity": i.quantity, "unit_price": str(i.unit_price)}
                for i in self.items],
            "total": str(self.total)    
        }


def _parse_item(raw: Any) -> OrderItem:
    if not isinstance(raw, dict):
        raise ValidationError("each item must be an object")
    sku = raw.get("sku")
    if not isinstance(sku, str) or not sku.strip():
        raise ValidationError("item.sku must be a non-empty string")
    qty = raw.get("quantity")
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValidationError("item.quantity must be a positive integer")
    try:
        price = Decimal(str(raw.get("unit_price")))
    except InvalidOperation:
        raise ValidationError("item.unit_price must be a number")
    if not price.is_finite() or price < 0:
        raise ValidationError("item.unit_price must be a non-negative number")
    return OrderItem(sku=sku.strip(), quantity=qty, unit_price=price)

def parse_order(payload: Any, order_id: str) -> Order:
    if not isinstance(payload, dict):
        raise ValidationError("body must be a JSON object")
    customer_id = payload.get("customer_id")
    if not isinstance(customer_id, str) or not customer_id.strip():
        raise ValidationError("customer_id must be a non-empty string")
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise ValidationError("items must be a non-empty list")
    items = tuple(_parse_item(i) for i in raw_items)
    total = sum((i.unit_price * i.quantity for i in items), Decimal("0"))
    return Order(order_id=order_id, customer_id=customer_id.strip(), items=items, total=total)
