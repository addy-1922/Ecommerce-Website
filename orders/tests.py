import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse

from myapp.models import Product
from orders.models import Order, OrderItem


User = get_user_model()


class CheckoutSecurityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="checkout_user",
            password="StrongPass!2026",
        )
        self.product = Product.objects.create(
            name="Checkout Test Product",
            price=Decimal("100.00"),
            description="Test product",
            stock=5,
            active=True,
        )
        self.idempotency_key = uuid.uuid4()

    def set_cart(self, quantity, price="0.01"):
        session = self.client.session
        session["cart"] = {
            str(self.product.pk): {"price": price, "qty": quantity}
        }
        session.save()

    def place_order(self):
        return self.client.post(
            reverse("place-order"),
            {"idempotency_key": str(self.idempotency_key)},
        )

    def test_anonymous_user_cannot_place_order(self):
        self.set_cart(1)
        response = self.place_order()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.product.stock, 5)

    def test_checkout_recalculates_price_and_decrements_stock(self):
        self.client.login(username="checkout_user", password="StrongPass!2026")
        self.set_cart(2, price="0.01")
        response = self.place_order()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        order = Order.objects.get()
        self.assertEqual(order.user, self.user)
        self.assertEqual(order.total_amount, Decimal("200.00"))

        item = OrderItem.objects.get(order=order)
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.unit_price, Decimal("100.00"))
        self.assertEqual(item.total_price, Decimal("200.00"))

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)
        self.assertNotIn("cart", self.client.session)

        self.product.price = Decimal("150.00")
        self.product.save(update_fields=["price"])
        item.refresh_from_db()
        self.assertEqual(item.unit_price, Decimal("100.00"))
        self.assertEqual(item.total_price, Decimal("200.00"))

    def test_repeated_checkout_request_creates_only_one_order(self):
        self.client.login(username="checkout_user", password="StrongPass!2026")
        self.set_cart(2)

        first_response = self.place_order()
        self.assertEqual(first_response.status_code, 200)
        first_order_id = first_response.json()["order_id"]

        # Simulate a browser retry using the same idempotency key.
        session = self.client.session
        session["cart"] = {
            str(self.product.pk): {"price": "100.00", "qty": 2}
        }
        session.save()

        second_response = self.place_order()
        self.assertEqual(second_response.status_code, 200)
        self.assertTrue(second_response.json()["duplicate"])
        self.assertEqual(second_response.json()["order_id"], first_order_id)
        self.assertEqual(Order.objects.count(), 1)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

    def test_checkout_requires_valid_idempotency_key(self):
        self.client.login(username="checkout_user", password="StrongPass!2026")
        self.set_cart(1)
        response = self.client.post(reverse("place-order"), {
            "idempotency_key": "not-a-uuid",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_product_cannot_be_deleted_while_order_references_it(self):
        order = Order.objects.create(user=self.user, total_amount=Decimal("100.00"))
        OrderItem.objects.create(
            order=order,
            product=self.product,
            quantity=1,
            unit_price=self.product.price,
        )

        with self.assertRaises(ProtectedError):
            self.product.delete()

    def test_checkout_rejects_quantity_above_stock(self):
        self.client.login(username="checkout_user", password="StrongPass!2026")
        self.set_cart(6)
        response = self.place_order()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)


from unittest.mock import patch
import hashlib
import hmac
import json
from django.test import override_settings
from orders.models import PaymentWebhookEvent


@override_settings(
    RAZORPAY_KEY_ID="rzp_test_key",
    RAZORPAY_KEY_SECRET="test_secret",
    RAZORPAY_WEBHOOK_SECRET="webhook_secret",
)
class RazorpayPaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="razor_user", password="StrongPass!2026")
        self.order = Order.objects.create(
            user=self.user, total_amount=Decimal("125.00"),
            gateway_order_id="order_test_123",
        )

    @patch("orders.views._razorpay_client")
    def test_existing_gateway_order_is_reused(self, factory):
        self.client.login(username="razor_user", password="StrongPass!2026")
        response = self.client.post(reverse("razorpay-create-order"), {"order_id": self.order.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["razorpay_order_id"], "order_test_123")
        factory.assert_not_called()

    @patch("orders.views._razorpay_client")
    def test_valid_signature_and_captured_payment_mark_order_paid(self, factory):
        factory.return_value.payment.fetch.return_value = {
            "order_id": "order_test_123", "amount": 12500,
            "currency": "INR", "status": "captured",
        }
        payment_id = "pay_test_123"
        signature = hmac.new(b"test_secret", f"order_test_123|{payment_id}".encode(), hashlib.sha256).hexdigest()
        self.client.login(username="razor_user", password="StrongPass!2026")
        response = self.client.post(reverse("razorpay-verify-payment"), {
            "order_id": self.order.pk, "razorpay_order_id": "order_test_123",
            "razorpay_payment_id": payment_id, "razorpay_signature": signature,
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["paid"])
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_paid)

    @patch("orders.views._razorpay_client")
    def test_invalid_payment_signature_does_not_mark_order_paid(self, factory):
        self.client.login(username="razor_user", password="StrongPass!2026")
        response = self.client.post(reverse("razorpay-verify-payment"), {
            "order_id": self.order.pk, "razorpay_order_id": "order_test_123",
            "razorpay_payment_id": "pay_test_123", "razorpay_signature": "invalid",
        })
        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.assertFalse(self.order.is_paid)

    def test_webhook_verifies_signature_and_deduplicates_event(self):
        payload = {"event": "payment.captured", "payload": {"payment": {"entity": {
            "id": "pay_webhook", "order_id": "order_test_123", "amount": 12500, "currency": "INR"
        }}}}
        body = json.dumps(payload, separators=(",", ":")).encode()
        signature = hmac.new(b"webhook_secret", body, hashlib.sha256).hexdigest()
        kwargs = {
            "data": body, "content_type": "application/json",
            "HTTP_X_RAZORPAY_SIGNATURE": signature, "HTTP_X_RAZORPAY_EVENT_ID": "evt_test_1",
        }
        first = self.client.post(reverse("razorpay-webhook"), **kwargs)
        second = self.client.post(reverse("razorpay-webhook"), **kwargs)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(PaymentWebhookEvent.objects.count(), 1)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_paid)

    def test_invalid_webhook_signature_is_rejected(self):
        response = self.client.post(
            reverse("razorpay-webhook"), data=b'{"event":"payment.captured"}',
            content_type="application/json", HTTP_X_RAZORPAY_SIGNATURE="bad",
            HTTP_X_RAZORPAY_EVENT_ID="evt_bad",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PaymentWebhookEvent.objects.count(), 0)


from datetime import timedelta
from django.core.management import call_command
from django.utils import timezone


class ExpiredOrderStockReleaseTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="expiry_user", password="StrongPass!2026")
        self.product = Product.objects.create(
            name="Reserved Product", price=Decimal("50.00"),
            description="Reservation test", stock=4, active=True,
        )
        self.order = Order.objects.create(
            user=self.user, total_amount=Decimal("100.00"),
            payment_expires_at=timezone.now() - timedelta(minutes=1),
        )
        OrderItem.objects.create(
            order=self.order, product=self.product, quantity=2,
            unit_price=Decimal("50.00"),
        )
        self.product.stock = 2
        self.product.save(update_fields=["stock"])

    def test_expired_unpaid_order_releases_stock(self):
        call_command("release_expired_orders")
        self.product.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.product.stock, 4)
        self.assertTrue(self.order.stock_released)
        self.assertEqual(self.order.payment_status, "expired")
        self.assertFalse(self.order.is_paid)

    def test_running_expiry_command_twice_does_not_double_release(self):
        call_command("release_expired_orders")
        call_command("release_expired_orders")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 4)

    def test_paid_order_stock_is_never_released(self):
        self.order.is_paid = True
        self.order.payment_status = "captured"
        self.order.save(update_fields=["is_paid", "payment_status"])
        call_command("release_expired_orders")
        self.product.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.product.stock, 2)
        self.assertFalse(self.order.stock_released)

    @patch("orders.views._razorpay_client")
    def test_captured_payment_after_reservation_expiry_is_flagged_for_refund(self, factory):
        factory.return_value.payment.fetch.return_value = {
            "order_id": "order_test_123", "amount": 12500,
            "currency": "INR", "status": "captured",
        }
        self.order.payment_expires_at = timezone.now() - timedelta(minutes=1)
        self.order.save(update_fields=["payment_expires_at"])
        product = Product.objects.create(
            name="Late Payment Product", price=Decimal("125.00"),
            description="Late payment test", stock=3, active=True,
        )
        OrderItem.objects.create(
            order=self.order, product=product, quantity=1,
            unit_price=Decimal("125.00"),
        )
        product.stock = 2
        product.save(update_fields=["stock"])
        payment_id = "pay_late_123"
        signature = hmac.new(
            b"test_secret", f"order_test_123|{payment_id}".encode(), hashlib.sha256
        ).hexdigest()
        self.client.login(username="razor_user", password="StrongPass!2026")
        response = self.client.post(reverse("razorpay-verify-payment"), {
            "order_id": self.order.pk, "razorpay_order_id": "order_test_123",
            "razorpay_payment_id": payment_id, "razorpay_signature": signature,
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["refund_required"])
        self.order.refresh_from_db()
        product.refresh_from_db()
        self.assertFalse(self.order.is_paid)
        self.assertTrue(self.order.stock_released)
        self.assertEqual(self.order.payment_status, "refund_required")
        self.assertEqual(product.stock, 3)
