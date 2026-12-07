from django.db import transaction
from django.utils import timezone

from myapp.models import Product
from .models import Order


def release_expired_order_stock(order_id):
    """
    Release reserved inventory once for an expired, unpaid order.
    The order row lock serializes this against payment verification/webhooks.
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().filter(pk=order_id).first()
        if (
            order is None
            or order.is_paid
            or order.stock_released
            or order.payment_expires_at is None
            or order.payment_expires_at > timezone.now()
        ):
            return False

        items = list(order.items.order_by("product_id"))
        for item in items:
            product = Product.objects.select_for_update().get(pk=item.product_id)
            product.stock += item.quantity
            product.save(update_fields=["stock"])

        order.stock_released = True
        order.payment_status = "expired"
        order.save(update_fields=["stock_released", "payment_status"])
        return True
