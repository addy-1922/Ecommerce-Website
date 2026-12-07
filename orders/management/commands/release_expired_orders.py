from django.core.management.base import BaseCommand
from django.utils import timezone

from orders.models import Order
from orders.services import release_expired_order_stock


class Command(BaseCommand):
    help = "Release inventory reserved by unpaid orders whose payment window expired."

    def handle(self, *args, **options):
        expired_ids = Order.objects.filter(
            is_paid=False,
            stock_released=False,
            payment_expires_at__lte=timezone.now(),
        ).values_list("pk", flat=True)

        released = 0
        for order_id in expired_ids.iterator():
            if release_expired_order_stock(order_id):
                released += 1

        self.stdout.write(self.style.SUCCESS(
            f"Released stock for {released} expired order(s)."
        ))
