from django.test import TestCase
from django.urls import reverse

from myapp.models import Product


class CartSecurityTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Cart Test Product",
            price="125.50",
            description="Test product",
            stock=5,
            active=True,
        )

    def test_add_rejects_zero_negative_and_non_numeric_quantities(self):
        for quantity in ("0", "-1", "abc"):
            response = self.client.post(
                reverse("cart_add"),
                {"product_id": self.product.pk, "product_quantity": quantity},
            )
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.session.get("cart", {}), {})

    def test_add_rejects_quantity_above_stock(self):
        response = self.client.post(
            reverse("cart_add"),
            {"product_id": self.product.pk, "product_quantity": "6"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.session.get("cart", {}), {})

    def test_add_accepts_valid_quantity(self):
        response = self.client.post(
            reverse("cart_add"),
            {"product_id": self.product.pk, "product_quantity": "2"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(response.json()["qty"], 2)
        self.assertEqual(
            self.client.session["cart"][str(self.product.pk)]["qty"], 2
        )

    def test_inactive_product_cannot_be_added(self):
        self.product.active = False
        self.product.save(update_fields=["active"])
        response = self.client.post(
            reverse("cart_add"),
            {"product_id": self.product.pk, "product_quantity": "1"},
        )
        self.assertEqual(response.status_code, 404)
