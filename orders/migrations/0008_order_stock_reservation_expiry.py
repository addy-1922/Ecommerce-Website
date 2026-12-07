from datetime import timedelta

from django.db import migrations, models


def backfill_payment_expiry(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    pending_orders = Order.objects.filter(
        payment_expires_at__isnull=True,
        is_paid=False,
    ).only("id", "created_at")
    for order in pending_orders.iterator():
        order.payment_expires_at = order.created_at + timedelta(minutes=15)
        order.save(update_fields=["payment_expires_at"])


class Migration(migrations.Migration):
    dependencies = [("orders", "0007_razorpay_payment_fields")]

    operations = [
        migrations.AlterField(
            model_name="order",
            name="payment_status",
            field=models.CharField(default="pending", max_length=30),
        ),
        migrations.AddField(
            model_name="order",
            name="payment_expires_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="order",
            name="stock_released",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(backfill_payment_expiry, migrations.RunPython.noop),
    ]
