
import hashlib
import hmac
import json
from urllib.parse import urlencode
from django.test import SimpleTestCase, TestCase, override_settings
from unittest.mock import patch
from apps.accounts.models import User
from apps.accounts.services.user_sync import sync_eitaa_user
from apps.accounts.services.authentication import authenticate_eitaa_user
from rest_framework.test import APITestCase
from rest_framework import status
from apps.accounts.services.eitaa_auth import (
    InvalidInitData,
    validate_init_data,
)

BOT_TOKEN = "test-bot-token"

def create_signed_init_data(user_id=123456789, auth_date=1700000000):
    data = {
        "auth_date": str(auth_date),
        "user": json.dumps(
            {
                "id": user_id,
                "first_name": "Test",
                "username": "test_user",
            },
            separators=(",", ":"),
        ),
    }

    data_check_string = "\n".join(
        f"{key}={value}"
        for key, value in sorted(data.items())
    )

    secret_key = hmac.new(
        key=b"WebAppData",
        msg=BOT_TOKEN.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()

    data["hash"] = hmac.new(
        key=secret_key,
        msg=data_check_string.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()

    return urlencode(data)


class ValidateInitDataTests(SimpleTestCase):
    @patch("apps.accounts.services.eitaa_auth.time.time")
    def test_valid_init_data(self, mock_time):
        mock_time.return_value = 1700000100
        init_data = create_signed_init_data()

        result = validate_init_data(init_data, BOT_TOKEN)

        self.assertEqual(result["user"]["id"], 123456789)

    @patch("apps.accounts.services.eitaa_auth.time.time")
    def test_expired_init_data(self, mock_time):
        mock_time.return_value = 1700005000
        init_data = create_signed_init_data()

        with self.assertRaises(InvalidInitData):
            validate_init_data(init_data, BOT_TOKEN)

    @patch("apps.accounts.services.eitaa_auth.time.time")
    def test_future_auth_date_is_rejected(self, mock_time):
        mock_time.return_value = 1700000000
        init_data = create_signed_init_data(auth_date=1700000100)

        with self.assertRaises(InvalidInitData):
            validate_init_data(init_data, BOT_TOKEN)

    def test_tampered_init_data_is_rejected(self):
        init_data = create_signed_init_data()
        tampered_data = init_data.replace("Test", "Hacker")

        with self.assertRaises(InvalidInitData):
            validate_init_data(tampered_data, BOT_TOKEN)

    def test_missing_hash_is_rejected(self):
        init_data = urlencode({"auth_date": "1700000000"})

        with self.assertRaises(InvalidInitData):
            validate_init_data(init_data, BOT_TOKEN)

    def test_duplicate_fields_are_rejected(self):
        init_data = (
            create_signed_init_data()
            + "&auth_date=1700000000"
        )

        with self.assertRaises(InvalidInitData):
            validate_init_data(init_data, BOT_TOKEN)

    
    @patch("apps.accounts.services.eitaa_auth.time.time")
    def test_missing_user_is_rejected(self, mock_time):
        mock_time.return_value = 1700000100

        data = {"auth_date": "1700000000"}
        data_check_string = "auth_date=1700000000"

        secret_key = hmac.new(
            key=b"WebAppData",
            msg=BOT_TOKEN.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()

        data["hash"] = hmac.new(
            key=secret_key,
            msg=data_check_string.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).hexdigest()

        init_data = urlencode(data)

        with self.assertRaises(InvalidInitData):
            validate_init_data(init_data, BOT_TOKEN)

    def test_invalid_auth_date_format_is_rejected(self):
        invalid_values = ["", "abc", "123abc", "+123", "-123"]

        for auth_date in invalid_values:
            with self.subTest(auth_date=auth_date):
                init_data = create_signed_init_data(auth_date=auth_date)

                with self.assertRaises(InvalidInitData):
                    validate_init_data(init_data, BOT_TOKEN)

    @patch(
        "apps.accounts.services.eitaa_auth.time.time",
        return_value=1700000100,
    )
    def test_invalid_user_id_is_rejected(self, mock_time):
        invalid_ids = ["12345", True, 0, -1, None]

        for user_id in invalid_ids:
            with self.subTest(user_id=user_id):
                init_data = create_signed_init_data(user_id=user_id)

                with self.assertRaises(InvalidInitData):
                    validate_init_data(init_data, BOT_TOKEN)

class UserSyncTests(TestCase):
    def test_creates_new_user(self):
        user_data = {
            "id": 12345,
            "username": "test_user",
            "first_name": "Ali",
            "last_name": "Ahmadi",
        }

        user = sync_eitaa_user(user_data)

        self.assertTrue(User.objects.filter(eitaa_user_id="12345").exists())
        self.assertEqual(user.eitaa_username, "test_user")
        self.assertEqual(user.first_name, "Ali")
        self.assertEqual(user.last_name, "Ahmadi")

    def test_updates_existing_user(self):
        user = User.objects.create_user(
            eitaa_user_id="12345",
            first_name="Old",
            last_name="Name",
        )

        user_data = {
            "id": 12345,
            "username": "new_user",
            "first_name": "Reza",
            "last_name": "Ahmadi",
        }

        updated_user = sync_eitaa_user(user_data)

        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(updated_user.id, user.id)
        self.assertEqual(updated_user.eitaa_username, "new_user")
        self.assertEqual(updated_user.first_name, "Reza")
        self.assertEqual(updated_user.last_name, "Ahmadi")

class EitaaAuthenticationTests(TestCase):
    @patch(
        "apps.accounts.services.authentication.validate_init_data"
    )
    def test_authenticates_valid_user(self, mock_validate):
        mock_validate.return_value = {
            "auth_date": "1700000000",
            "user": {
                "id": 12345,
                "username": "test_user",
                "first_name": "Ali",
                "last_name": "Ahmadi",
            },
        }

        user = authenticate_eitaa_user(
            init_data="valid_init_data",
            bot_token="test_bot_token",
        )

        self.assertEqual(user.eitaa_user_id, "12345")
        self.assertEqual(user.eitaa_username, "test_user")
        self.assertEqual(User.objects.count(), 1)

    @patch(
        "apps.accounts.services.authentication.validate_init_data",
        side_effect=InvalidInitData("Invalid signature."),
    )
    def test_rejects_invalid_init_data(self, mock_validate):
        with self.assertRaises(InvalidInitData):
            authenticate_eitaa_user(
                init_data="invalid_init_data",
                bot_token="test_bot_token",
            )

        self.assertEqual(User.objects.count(), 0)

class EitaaAuthenticationAPITests(APITestCase):

    @override_settings(EITAA_BOT_TOKEN="test_bot_token")
    @patch(
        "apps.accounts.api.views.authenticate_eitaa_user"
    )
    def test_successful_authentication_creates_session(
        self,
        mock_authenticate,
    ):
        user = User.objects.create_user(
            eitaa_user_id="12345",
            first_name="Ali",
            last_name="Ahmadi",
        )
        mock_authenticate.return_value = user

        response = self.client.post(
            "/api/v1/accounts/auth/eitaa/",
            {"init_data": "valid_init_data"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["detail"], "Authentication successful.")
        self.assertEqual(
            self.client.session["_auth_user_id"],
            str(user.pk),
        )

    def test_missing_init_data_is_rejected(self):
        response = self.client.post(
            "/api/v1/accounts/auth/eitaa/",
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
    @override_settings(EITAA_BOT_TOKEN="test_bot_token")
    @patch(
        "apps.accounts.api.views.authenticate_eitaa_user"
    )
    def test_inactive_user_cannot_authenticate(
        self,
        mock_authenticate,
    ):
        user = User.objects.create_user(
            eitaa_user_id="12345",
            is_active=False,
        )
        mock_authenticate.return_value = user

        response = self.client.post(
            "/api/v1/accounts/auth/eitaa/",
            {"init_data": "valid_init_data"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_authentication_requires_csrf_token(self):
        client = self.client_class(enforce_csrf_checks=True)

        response = client.post(
            "/api/v1/accounts/auth/eitaa/",
            {"init_data": "valid_init_data"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    @override_settings(EITAA_BOT_TOKEN="test_bot_token")
    @patch("apps.accounts.api.views.authenticate_eitaa_user")
    def test_authentication_with_csrf_token(self, mock_authenticate):
        user = User.objects.create_user(eitaa_user_id="123456789")
        mock_authenticate.return_value = user

        client = self.client_class(enforce_csrf_checks=True)

        csrf_response = client.get("/api/v1/accounts/csrf/")
        csrf_token = csrf_response.cookies["csrftoken"].value

        response = client.post(
            "/api/v1/accounts/auth/eitaa/",
            {"init_data": "valid_init_data"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.wsgi_request.user.is_authenticated)
        mock_authenticate.assert_called_once()

    def test_csrf_endpoint_sets_cookie(self):
        client = self.client_class(enforce_csrf_checks=True)

        response = client.get("/api/v1/accounts/csrf/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("csrftoken", response.cookies)
        self.assertIn("csrftoken", client.cookies)

class UserManagerTests(TestCase):
    def test_create_user_rejects_empty_eitaa_user_id(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(eitaa_user_id="")

    def test_create_user_rejects_whitespace_eitaa_user_id(self):
        with self.assertRaises(ValueError):
            User.objects.create_user(eitaa_user_id="   ")