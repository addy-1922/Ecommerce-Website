from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from myapp.models import Product
from orders.models import Address, Order

User = get_user_model()


class AuthenticationApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="api_user",
            email="api@example.com",
            password="StrongPass!2026",
        )

    def test_register_creates_user(self):
        response = self.client.post(
            "/api/v1/auth/register/",
            {
                "username": "new_api_user",
                "email": "newapi@example.com",
                "password": "StrongPass!2026",
                "password_confirm": "StrongPass!2026",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(username="new_api_user").exists())

    def test_current_user_requires_authentication(self):
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_current_user_returns_authenticated_user(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get("/api/v1/auth/me/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], self.user.username)


class AddressApiTests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username="user_a", password="StrongPass!2026"
        )
        self.user_b = User.objects.create_user(
            username="user_b", password="StrongPass!2026"
        )

        self.address_a = Address.objects.create(
            user=self.user_a,
            full_name="User A",
            phone="9876543210",
            line1="Street A",
            line2="",
            city="Pune",
            state="Maharashtra",
            postal_code="411001",
            country="India",
        )

        self.address_b = Address.objects.create(
            user=self.user_b,
            full_name="User B",
            phone="9876543211",
            line1="Street B",
            line2="",
            city="Pune",
            state="Maharashtra",
            postal_code="411002",
            country="India",
        )

    def test_addresses_require_authentication(self):
        response = self.client.get("/api/v1/addresses/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_sees_only_own_addresses(self):
        self.client.force_authenticate(user=self.user_a)
        response = self.client.get("/api/v1/addresses/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.address_a.id, returned_ids)
        self.assertNotIn(self.address_b.id, returned_ids)

    def test_user_cannot_retrieve_another_users_address(self):
        self.client.force_authenticate(user=self.user_a)
        response = self.client.get(
            f"/api/v1/addresses/{self.address_b.id}/"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_address_creation_assigns_authenticated_user(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            "/api/v1/addresses/",
            {
                "full_name": "New Address",
                "phone": "9876543212",
                "line1": "New Street",
                "line2": "Apartment 1",
                "city": "Pune",
                "state": "Maharashtra",
                "postal_code": "411003",
                "country": "India",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_address = Address.objects.get(id=response.data["id"])
        self.assertEqual(created_address.user, self.user_a)


class OrderApiTests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username="order_user_a", password="StrongPass!2026"
        )
        self.user_b = User.objects.create_user(
            username="order_user_b", password="StrongPass!2026"
        )

        self.order_a = Order.objects.create(
            user=self.user_a, total_amount=100
        )
        self.order_b = Order.objects.create(
            user=self.user_b, total_amount=200
        )

    def test_orders_require_authentication(self):
        response = self.client.get("/api/v1/orders/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_sees_only_own_orders(self):
        self.client.force_authenticate(user=self.user_a)
        response = self.client.get("/api/v1/orders/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        returned_ids = [item["id"] for item in response.data["results"]]
        self.assertIn(self.order_a.id, returned_ids)
        self.assertNotIn(self.order_b.id, returned_ids)

    def test_user_cannot_retrieve_another_users_order(self):
        self.client.force_authenticate(user=self.user_a)
        response = self.client.get(
            f"/api/v1/orders/{self.order_b.id}/"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ProductApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="normal_user", password="StrongPass!2026"
        )

        self.product = Product.objects.create(
            name="Test Product",
            price=499.0,
            description="Product for API testing",
            stock=10,
            active=True,
        )

    def test_product_list_is_public(self):
        response = self.client.get("/api/v1/products/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_normal_user_cannot_create_product(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/v1/products/",
            {
                "name": "Unauthorized Product",
                "price": 100,
                "description": "Should not be created",
                "stock": 5,
                "active": True,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(
            Product.objects.filter(name="Unauthorized Product").exists()
        )

    def test_normal_user_cannot_update_product(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.patch(
            f"/api/v1/products/{self.product.slug}/",
            {"price": 1},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.product.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("499.00"))

    def test_normal_user_cannot_delete_product(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.delete(
            f"/api/v1/products/{self.product.slug}/"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Product.objects.filter(id=self.product.id).exists())
