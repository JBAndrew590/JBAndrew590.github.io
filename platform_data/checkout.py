"""Trusted checkout seam. Store operation IDs are persisted before dispatch."""
from .ledger import validate


def from_checkout(*, operation_id, order_id, sku, amount_idr, occurred_at,
                  received_at, event_type, payment_id=None):
    event = dict(version=1, event_id=operation_id, order_id=order_id, product=sku,
                 event_type=event_type, amount_idr=amount_idr, currency="IDR",
                 occurred_at=occurred_at, received_at=received_at, payment_id=payment_id)
    error = validate(event)
    if error:
        raise ValueError(error)
    return event
