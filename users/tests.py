from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountSecurityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="account_user",
            password="StrongPass!2026",
        )

    def test_profile_requires_authentication(self):
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_profile_is_available_to_authenticated_user(self):
        self.client.login(username="account_user", password="StrongPass!2026")
        response = self.client.get(reverse("profile"))
        self.assertEqual(response.status_code, 200)

    def test_logout_rejects_get_requests(self):
        self.client.login(username="account_user", password="StrongPass!2026")
        response = self.client.get(reverse("logout"))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_logout_accepts_post_requests(self):
        self.client.login(username="account_user", password="StrongPass!2026")
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("index"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_redirects_to_safe_next_url(self):
        response = self.client.post(
            f'{reverse("login")}?next=/profile',
            {
                "username": "account_user",
                "password": "StrongPass!2026",
                "next": "/profile",
            },
        )
        self.assertRedirects(response, "/profile", fetch_redirect_response=False)

    def test_login_rejects_external_next_url(self):
        response = self.client.post(
            f'{reverse("login")}?next=https://evil.example',
            {
                "username": "account_user",
                "password": "StrongPass!2026",
                "next": "https://evil.example",
            },
        )
        self.assertRedirects(response, reverse("index"), fetch_redirect_response=False)

    def test_invalid_email_verification_link_does_not_raise(self):
        response = self.client.get(
            reverse(
                "email-verification",
                kwargs={"uidb64": "not-valid-uid", "token": "invalid-token"},
            )
        )
        self.assertRedirects(
            response,
            reverse("email-verification-failed"),
            fetch_redirect_response=False,
        )
