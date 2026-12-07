from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("orders", "0007_razorpay_payment_fields")]
    operations = [
        migrations.AlterField(
            model_name="order", name="payment_status",
            field=models.CharField(default="pending", max_length=30),
        ),
        migrations.AddField(
            model_name="order", name="payment_expires_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="order", name="stock_released",
            field=models.BooleanField(default=False),
        ),
    ]
