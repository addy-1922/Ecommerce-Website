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

    def set_cart(self, quantity, price="0.01"):
        session = self.client.session
        session["cart"] = {
            str(self.product.pk): {"price": price, "qty": quantity}
        }
        session.save()

    def test_anonymous_user_cannot_place_order(self):
        self.set_cart(1)
        response = self.client.post(reverse("place-order"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.product.stock, 5)

    def test_checkout_recalculates_price_and_decrements_stock(self):
        self.client.login(username="checkout_user", password="StrongPass!2026")
        self.set_cart(2, price="0.01")
        response = self.client.post(reverse("place-order"))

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
        response = self.client.post(reverse("place-order"))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)
