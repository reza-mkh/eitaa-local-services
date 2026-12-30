import tempfile
import uuid
from io import BytesIO

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import connections, close_old_connections
from django.test import TransactionTestCase

from apps.requests import services as request_services

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.forms import ImageField as DjangoImageField
from django.test import TestCase, override_settings
from django.contrib.auth.models import AnonymousUser
from PIL import Image
from unittest.mock import patch
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User, UserRole
from apps.catalog.models import (
    Category,
    Service,
    ServiceSpecialty,
    Specialty,
)
from apps.requests.validators import MAX_REQUEST_IMAGE_SIZE
from apps.requests.services import validate_request_image_count, add_request_images, delete_request_image, replace_request_image
from apps.requests.services import reorder_request_images, can_view_request_images, get_request_image_file, RequestResolutionHistory
from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)
from apps.requests.models import (
    RequestImage,
    RequestSpecialistPermission,
    RequestSpecialty,
    RequestServiceArea,
    ServiceRequest,
)
from apps.requests.services import create_service_request
from django.utils import timezone

from datetime import timedelta

from apps.conversations.models import Conversation
from apps.offers.models import Offer

from apps.requests.models import (
    FinalAgreement,
    RequestStatusHistory,
)

from apps.requests.services import (
    request_final_agreement,
    respond_to_final_agreement,
    expire_final_agreements,
)
from rest_framework import status
from apps.notifications.models import Notification

def create_test_image(name="test.png"):
    image_buffer = BytesIO()
    Image.new("RGB", (100, 100), color="blue").save(
        image_buffer,
        format="PNG",
    )
    return SimpleUploadedFile(
        name=name,
        content=image_buffer.getvalue(),
        content_type="image/png",
    )

class RequestImageModelTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="test-customer-001",
        )

        self.category = Category.objects.create(
            name="Home Services",
            slug="home-services",
        )

        self.service = Service.objects.create(
            category=self.category,
            name="Plumbing",
            slug="plumbing",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="Repair a water pipe",
            description="The kitchen water pipe is leaking.",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

    def test_request_image_creation(self):
        image = RequestImage.objects.create(
            service_request=self.service_request,
            display_order=0,
        )

        self.assertIsNotNone(image.id)
        self.assertEqual(image.service_request, self.service_request)
        self.assertEqual(image.display_order, 0)

    def test_request_images_are_ordered_by_display_order(self):
        second_image = RequestImage.objects.create(
            service_request=self.service_request,
            display_order=1,
        )
        first_image = RequestImage.objects.create(
            service_request=self.service_request,
            display_order=0,
        )

        images = list(self.service_request.images.all())

        self.assertEqual(images, [first_image, second_image])

    def test_duplicate_display_order_is_rejected(self):
        RequestImage.objects.create(
            service_request=self.service_request,
            display_order=0,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                RequestImage.objects.create(
                    service_request=self.service_request,
                    display_order=0,
                )
    def test_negative_display_order_is_invalid(self):

        image = RequestImage(
            service_request=self.service_request,
            display_order=-1,
        )

        with self.assertRaises(ValidationError):
            image.full_clean()

    def test_request_image_file_upload(self):
        image_file = SimpleUploadedFile(
            name="test-image.jpg",
            content=(
                b"\xff\xd8\xff\xe0"
                b"\x00\x10JFIF"
                b"\x00\x01\x01\x00"
                b"\x00\x01\x00\x01"
                b"\x00\x00"
                b"\xff\xd9"
            ),
            content_type="image/jpeg",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            with override_settings(MEDIA_ROOT=temp_dir):
                image = RequestImage.objects.create(
                    service_request=self.service_request,
                    image=image_file,
                    display_order=0,
                )

                self.assertTrue(
                    image.image.name.startswith("request_images/")
                )

    def test_valid_image_passes_model_validation(self):
        image_buffer = BytesIO()
        Image.new("RGB", (100, 100), color="blue").save(
            image_buffer,
            format="PNG",
        )

        image_file = SimpleUploadedFile(
            name="valid-image.png",
            content=image_buffer.getvalue(),
            content_type="image/png",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        image.full_clean()

    def test_invalid_image_content_is_rejected(self):
        image_file = SimpleUploadedFile(
            name="invalid-image.png",
            content=b"This is not a valid image.",
            content_type="image/png",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        with self.assertRaises(ValidationError):
            image.full_clean()

    def test_non_image_file_is_rejected(self):
        text_file = SimpleUploadedFile(
            name="document.txt",
            content=b"This is a text document.",
            content_type="text/plain",
        )

        with self.assertRaises(ValidationError):
            DjangoImageField().clean(text_file)

    def test_image_size_limit_is_enforced(self):
        image_file = SimpleUploadedFile(
            name="large-image.png",
            content=b"x" * (MAX_REQUEST_IMAGE_SIZE + 1),
            content_type="image/png",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        with self.assertRaises(ValidationError):
            image.full_clean()

    def test_valid_webp_image_passes_validation(self):
        image_buffer = BytesIO()
        Image.new("RGB", (100, 100), color="blue").save(
            image_buffer,
            format="WEBP",
        )

        image_file = SimpleUploadedFile(
            name="valid-image.webp",
            content=image_buffer.getvalue(),
            content_type="image/webp",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        image.full_clean()

    def test_unsupported_image_format_is_rejected(self):
        image_buffer = BytesIO()
        Image.new("RGB", (100, 100), color="blue").save(
            image_buffer,
            format="BMP",
        )

        image_file = SimpleUploadedFile(
            name="unsupported-image.bmp",
            content=image_buffer.getvalue(),
            content_type="image/bmp",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        with self.assertRaises(ValidationError):
            image.full_clean()

    def test_image_exceeding_max_width_is_rejected(self):
        image_buffer = BytesIO()
        Image.new("RGB", (2561, 100), color="blue").save(
            image_buffer,
            format="PNG",
        )

        image_file = SimpleUploadedFile(
            name="wide-image.png",
            content=image_buffer.getvalue(),
            content_type="image/png",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        with self.assertRaises(ValidationError):
            image.full_clean()

    def test_image_exceeding_max_height_is_rejected(self):
        image_buffer = BytesIO()
        Image.new("RGB", (100, 2561), color="blue").save(
            image_buffer,
            format="PNG",
        )

        image_file = SimpleUploadedFile(
            name="tall-image.png",
            content=image_buffer.getvalue(),
            content_type="image/png",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        with self.assertRaises(ValidationError):
            image.full_clean()

    def test_image_with_maximum_dimensions_is_accepted(self):
        image_buffer = BytesIO()
        Image.new("RGB", (2560, 2560), color="blue").save(
            image_buffer,
            format="PNG",
        )

        image_file = SimpleUploadedFile(
            name="maximum-image.png",
            content=image_buffer.getvalue(),
            content_type="image/png",
        )

        image = RequestImage(
            service_request=self.service_request,
            image=image_file,
            display_order=0,
        )

        image.full_clean()

    def test_request_image_count_within_limit_is_valid(self):
        RequestImage.objects.create(
            service_request=self.service_request,
            display_order=0,
        )
        RequestImage.objects.create(
            service_request=self.service_request,
            display_order=1,
        )

        validate_request_image_count(self.service_request, 1)

    def test_request_image_count_exceeding_limit_is_rejected(self):
        for display_order in range(3):
            RequestImage.objects.create(
                service_request=self.service_request,
                display_order=display_order,
            )

        with self.assertRaises(ValidationError):
            validate_request_image_count(self.service_request, 1)

    def test_add_request_images_successfully(self):
        images = [
            create_test_image("image-1.png"),
            create_test_image("image-2.png"),
        ]

        created_images = add_request_images(
            self.service_request,
            images,
        )

        self.assertEqual(len(created_images), 2)
        self.assertEqual(
            list(
                RequestImage.objects.filter(
                    service_request=self.service_request,
                ).values_list("display_order", flat=True)
            ),
            [0, 1],
        )

    def test_add_request_images_exceeding_limit_is_rejected(self):
        images = [
            create_test_image("image-1.png"),
            create_test_image("image-2.png"),
            create_test_image("image-3.png"),
            create_test_image("image-4.png"),
        ]

        with self.assertRaises(ValidationError):
            add_request_images(
                self.service_request,
                images,
            )

        self.assertEqual(
            RequestImage.objects.filter(
                service_request=self.service_request,
            ).count(),
            0,
        )

    def test_add_exactly_maximum_request_images(self):
        images = [
            create_test_image("image-1.png"),
            create_test_image("image-2.png"),
            create_test_image("image-3.png"),
        ]

        created_images = add_request_images(
            self.service_request,
            images,
        )

        self.assertEqual(len(created_images), 3)
        self.assertEqual(
            RequestImage.objects.filter(
                service_request=self.service_request,
            ).count(),
            3,
        )

    def test_adding_images_incrementally_respects_limit(self):
        first_batch = [
            create_test_image("image-1.png"),
            create_test_image("image-2.png"),
        ]

        add_request_images(self.service_request, first_batch)

        second_batch = [
            create_test_image("image-3.png"),
        ]

        add_request_images(self.service_request, second_batch)

        with self.assertRaises(ValidationError):
            add_request_images(
                self.service_request,
                [create_test_image("image-4.png")],
            )

        self.assertEqual(
            RequestImage.objects.filter(
                service_request=self.service_request,
            ).count(),
            3,
        )

    def test_invalid_image_does_not_create_any_images(self):
        images = [
            create_test_image("image-1.png"),
            SimpleUploadedFile(
                name="invalid-image.png",
                content=b"not a valid image",
                content_type="image/png",
            ),
        ]

        with self.assertRaises(ValidationError):
            add_request_images(
                self.service_request,
                images,
            )

        self.assertEqual(
            RequestImage.objects.filter(
                service_request=self.service_request,
            ).count(),
            0,
        )

    def test_delete_request_image_successfully(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with override_settings(MEDIA_ROOT=temp_dir):
                created_images = add_request_images(
                    self.service_request,
                    [create_test_image()],
                )
                request_image = created_images[0]
                image_path = request_image.image.path

                self.assertTrue(
                    __import__("os").path.exists(image_path)
                )

                with self.captureOnCommitCallbacks(execute=True):
                    delete_request_image(
                        self.service_request,
                        request_image.id,
                    )

                self.assertFalse(
                    RequestImage.objects.filter(
                        pk=request_image.id,
                    ).exists()
                )
                self.assertFalse(
                    __import__("os").path.exists(image_path)
                )

    def test_delete_request_image_is_rejected_when_request_is_not_active(self):
        request_image = RequestImage.objects.create(
            service_request=self.service_request,
            display_order=0,
        )

        self.service_request.status = ServiceRequest.Status.IN_CONVERSATION
        self.service_request.save()

        with self.assertRaises(ValidationError):
            delete_request_image(
                self.service_request,
                request_image.id,
            )

        self.assertTrue(
            RequestImage.objects.filter(
                pk=request_image.id,
            ).exists()
        )

    def test_delete_request_image_reorders_remaining_images(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with override_settings(MEDIA_ROOT=temp_dir):
                images = [
                    create_test_image("image-1.png"),
                    create_test_image("image-2.png"),
                    create_test_image("image-3.png"),
                ]

                created_images = add_request_images(
                    self.service_request,
                    images,
                )

                image_to_delete = created_images[1]

                with self.captureOnCommitCallbacks(execute=True):
                    delete_request_image(
                        self.service_request,
                        image_to_delete.id,
                    )

                remaining_orders = list(
                    RequestImage.objects.filter(
                        service_request=self.service_request,
                    ).order_by("display_order").values_list(
                        "display_order",
                        flat=True,
                    )
                )

                self.assertEqual(remaining_orders, [0, 1])

    def test_replace_request_image_successfully(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with override_settings(MEDIA_ROOT=temp_dir):
                created_images = add_request_images(
                    self.service_request,
                    [create_test_image("old-image.png")],
                )
                request_image = created_images[0]
                old_image_path = request_image.image.path

                with self.captureOnCommitCallbacks(execute=True):
                    replaced_image = replace_request_image(
                        self.service_request,
                        request_image.id,
                        create_test_image("new-image.png"),
                    )

                replaced_image.refresh_from_db()

                self.assertNotEqual(
                    replaced_image.image.name,
                    "request_images/old-image.png",
                )
                self.assertTrue(replaced_image.image.storage.exists(
                    replaced_image.image.name
                ))
                self.assertFalse(
                    __import__("os").path.exists(old_image_path)
                )

    def test_replace_request_image_is_rejected_when_request_is_not_active(self):
        created_images = add_request_images(
            self.service_request,
            [create_test_image()],
        )
        request_image = created_images[0]
        old_image_name = request_image.image.name

        self.service_request.status = ServiceRequest.Status.IN_CONVERSATION
        self.service_request.save()

        with self.assertRaises(ValidationError):
            replace_request_image(
                self.service_request,
                request_image.id,
                create_test_image("new-image.png"),
            )

        request_image.refresh_from_db()
        self.assertEqual(request_image.image.name, old_image_name)

    def test_old_image_is_preserved_when_replacement_save_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with override_settings(MEDIA_ROOT=temp_dir):
                created_images = add_request_images(
                    self.service_request,
                    [create_test_image("old-image.png")],
                )
                request_image = created_images[0]
                old_image_name = request_image.image.name
                image_storage = request_image.image.storage

                with patch.object(
                    RequestImage,
                    "save",
                    side_effect=OSError("Simulated storage failure"),
                ):
                    with self.assertRaises(OSError):
                        replace_request_image(
                            self.service_request,
                            request_image.id,
                            create_test_image("new-image.png"),
                        )

                request_image.refresh_from_db()

                self.assertEqual(
                    request_image.image.name,
                    old_image_name,
                )
                self.assertTrue(
                    image_storage.exists(old_image_name)
                )

    def test_reorder_request_images_successfully(self):
        images = [
            create_test_image("image-1.png"),
            create_test_image("image-2.png"),
            create_test_image("image-3.png"),
        ]

        created_images = add_request_images(
            self.service_request,
            images,
        )

        new_order = [
            created_images[2].id,
            created_images[0].id,
            created_images[1].id,
        ]

        reorder_request_images(self.service_request, new_order)

        actual_order = list(
            RequestImage.objects.filter(
                service_request=self.service_request,
            ).order_by("display_order").values_list("id", flat=True)
        )

        self.assertEqual(actual_order, new_order)

    def test_reorder_request_images_with_duplicate_ids_is_rejected(self):
        created_images = add_request_images(
            self.service_request,
            [
                create_test_image("image-1.png"),
                create_test_image("image-2.png"),
            ],
        )

        with self.assertRaises(ValidationError):
            reorder_request_images(
                self.service_request,
                [created_images[0].id, created_images[0].id],
            )

    def test_reorder_request_images_with_missing_id_is_rejected(self):
        created_images = add_request_images(
            self.service_request,
            [
                create_test_image("image-1.png"),
                create_test_image("image-2.png"),
            ],
        )

        with self.assertRaises(ValidationError):
            reorder_request_images(
                self.service_request,
                [created_images[0].id],
            )

    def test_reorder_request_images_is_rejected_when_request_is_not_active(self):
        created_images = add_request_images(
            self.service_request,
            [
                create_test_image("image-1.png"),
                create_test_image("image-2.png"),
            ],
        )

        self.service_request.status = ServiceRequest.Status.IN_CONVERSATION
        self.service_request.save()

        with self.assertRaises(ValidationError):
            reorder_request_images(
                self.service_request,
                [
                    created_images[1].id,
                    created_images[0].id,
                ],
            )

        actual_order = list(
            RequestImage.objects.filter(
                service_request=self.service_request,
            ).order_by("display_order").values_list("id", flat=True)
        )

        self.assertEqual(
            actual_order,
            [image.id for image in created_images],
        )


class RequestImageAccessTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="access-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="access-specialist",
        )
        self.other_user = User.objects.create_user(
            eitaa_user_id="access-other",
        )
        self.admin = User.objects.create_superuser(
            eitaa_user_id="access-admin",
        )

        category = Category.objects.create(
            name="Access Services",
            slug="access-services",
        )
        service = Service.objects.create(
            category=category,
            name="Access Service",
            slug="access-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=service,
            title="Test request",
            description="Test description",
            service_name_snapshot=service.name,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

    def test_customer_can_view_request_images(self):
        self.assertTrue(
            can_view_request_images(
                self.customer,
                self.service_request,
            )
        )

    def test_assigned_specialist_can_view_request_images(self):
        self.service_request.assigned_specialist = self.specialist
        self.service_request.save(
            update_fields=["assigned_specialist"],
        )

        self.assertTrue(
            can_view_request_images(
                self.specialist,
                self.service_request,
            )
        )

    def test_permitted_specialist_can_view_request_images(self):
        RequestSpecialistPermission.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            granted_by=self.customer,
        )

        self.assertTrue(
            can_view_request_images(
                self.specialist,
                self.service_request,
            )
        )

    def test_superuser_can_view_request_images(self):
        self.assertTrue(
            can_view_request_images(
                self.admin,
                self.service_request,
            )
        )

    def test_unrelated_user_cannot_view_request_images(self):
        self.assertFalse(
            can_view_request_images(
                self.other_user,
                self.service_request,
            )
        )

    def test_anonymous_user_cannot_view_request_images(self):
        self.assertFalse(
            can_view_request_images(
                AnonymousUser(),
                self.service_request,
            )
        )

    def test_permitted_specialist_can_view_images_after_request_completion(self):
        RequestSpecialistPermission.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            granted_by=self.customer,
        )

        self.service_request.status = ServiceRequest.Status.COMPLETED
        self.service_request.save(update_fields=["status"])

        self.assertTrue(
            can_view_request_images(
                self.specialist,
                self.service_request,
            )
        )

    def test_unpermitted_specialist_cannot_view_request_images(self):
        self.assertFalse(
            can_view_request_images(
                self.specialist,
                self.service_request,
            )
        )


    def test_authorized_user_can_get_request_image_file(self):
        image = create_test_image()

        request_image = add_request_images(
            self.service_request,
            [image],
        )[0]

        result = get_request_image_file(
            self.customer,
            request_image.id,
        )

        self.assertTrue(result)
        self.assertTrue(result.storage.exists(result.name))


    def test_unauthorized_user_cannot_get_request_image_file(self):
        image = create_test_image()

        request_image = add_request_images(
            self.service_request,
            [image],
        )[0]

        with self.assertRaises(ValidationError):
            get_request_image_file(
                self.other_user,
                request_image.id,
            )

    def test_authenticated_customer_can_download_request_image(self):
        request_image = add_request_images(
            self.service_request,
            [create_test_image()],
        )[0]

        client = APIClient()
        client.force_authenticate(user=self.customer)

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": request_image.id},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        content = b"".join(response.streaming_content)
        self.assertTrue(content.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_unauthorized_user_cannot_download_request_image(self):
        request_image = add_request_images(
            self.service_request,
            [create_test_image()],
        )[0]

        client = APIClient()
        client.force_authenticate(user=self.other_user)

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": request_image.id},
            )
        )

        self.assertEqual(response.status_code, 404)


    def test_anonymous_user_cannot_download_request_image(self):
        request_image = add_request_images(
            self.service_request,
            [create_test_image()],
        )[0]

        client = APIClient()

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": request_image.id},
            )
        )

        self.assertIn(response.status_code, [401, 403])

    def test_nonexistent_request_image_returns_404(self):
        client = APIClient()
        client.force_authenticate(user=self.customer)

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": uuid.uuid4()},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_permitted_specialist_can_download_request_image(self):
        RequestSpecialistPermission.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            granted_by=self.customer,
        )

        request_image = add_request_images(
            self.service_request,
            [create_test_image()],
        )[0]

        client = APIClient()
        client.force_authenticate(user=self.specialist)

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": request_image.id},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")

    def test_permitted_specialist_can_download_image_after_completion(self):
        RequestSpecialistPermission.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            granted_by=self.customer,
        )

        self.service_request.status = ServiceRequest.Status.COMPLETED
        self.service_request.save(update_fields=["status"])

        request_image = add_request_images(
            self.service_request,
            [create_test_image()],
        )[0]

        client = APIClient()
        client.force_authenticate(user=self.specialist)

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": request_image.id},
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_superuser_can_download_request_image(self):
        request_image = add_request_images(
            self.service_request,
            [create_test_image()],
        )[0]

        client = APIClient()
        client.force_authenticate(user=self.admin)

        response = client.get(
            reverse(
                "requests:request-image",
                kwargs={"image_id": request_image.id},
            )
        )

        self.assertEqual(response.status_code, 200)

class ServiceRequestCreationTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="creation-customer-001",
            first_name="Test",
            last_name="Customer",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.category = Category.objects.create(
            name="Creation Services",
            slug="creation-services",
        )

        self.service = Service.objects.create(
            category=self.category,
            name="Creation Service",
            slug="creation-service",
        )

        self.specialty = Specialty.objects.create(
            name="Creation Specialty",
            slug="creation-specialty",
        )

        ServiceSpecialty.objects.create(
            service=self.service,
            specialty=self.specialty,
        )

        self.country = Country.objects.create(
            name="Test Country",
        )

        self.province = Province.objects.create(
            country=self.country,
            name="Test Province",
        )

        self.county = County.objects.create(
            province=self.province,
            name="Test County",
        )

        self.city = City.objects.create(
            county=self.county,
            name="Test City",
        )

        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Test Neighborhood",
        )

    def test_create_service_request_successfully(self):
        idempotency_key = uuid.uuid4()

        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="Repair a water pipe",
            description="The kitchen water pipe is leaking.",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=idempotency_key,
        )

        self.assertEqual(service_request.customer, self.customer)
        self.assertEqual(service_request.service, self.service)
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.ACTIVE,
        )
        self.assertEqual(
            service_request.service_name_snapshot,
            self.service.name,
        )
        self.assertEqual(
            service_request.customer_name_snapshot,
            "Test Customer",
        )
        self.assertEqual(
            service_request.specialties.count(),
            1,
        )
        self.assertEqual(
            service_request.specialties.first().specialty,
            self.specialty,
        )
        self.assertEqual(
            service_request.specialties.first().specialty_name_snapshot,
            self.specialty.name,
        )
        self.assertEqual(service_request.service_areas.count(), 1)
        self.assertEqual(
            service_request.service_areas.first().location_type,
            "neighborhood",
        )
        self.assertEqual(
            service_request.service_areas.first().location_id,
            self.neighborhood.id,
        )
        self.assertEqual(
            service_request.service_areas.first().location_name_snapshot,
            self.neighborhood.name,
        )

    def test_same_idempotency_key_does_not_create_duplicate_request(self):
        idempotency_key = uuid.uuid4()

        first_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="Repair a water pipe",
            description="The kitchen water pipe is leaking.",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=idempotency_key,
        )

        second_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="Another title",
            description="Another description",
            service_areas=[
                {
                    "location_type": "city",
                    "location_id": self.city.id,
                },
            ],
            idempotency_key=idempotency_key,
        )

        self.assertEqual(first_request.id, second_request.id)
        self.assertEqual(ServiceRequest.objects.count(), 1)

    def test_create_request_is_rejected_without_customer_role(self):
        self.customer.roles.all().delete()

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_is_rejected_for_inactive_customer(self):
        self.customer.is_active = False
        self.customer.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_is_rejected_for_inactive_service(self):
        self.service.is_active = False
        self.service.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_is_rejected_for_inactive_category(self):
        self.category.is_active = False
        self.category.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_snapshots_only_active_specialties(self):
        self.specialty.is_active = False
        self.specialty.save(update_fields=["is_active"])

        active_specialty = Specialty.objects.create(
            name="Active Creation Specialty",
            slug="active-creation-specialty",
        )

        ServiceSpecialty.objects.create(
            service=self.service,
            specialty=active_specialty,
        )

        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="Repair a water pipe",
            description="The kitchen water pipe is leaking.",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=uuid.uuid4(),
        )

        self.assertEqual(service_request.specialties.count(), 1)
        self.assertEqual(
            service_request.specialties.first().specialty,
            active_specialty,
        )

    def test_create_request_is_rejected_for_inactive_location(self):
        self.city.is_active = False
        self.city.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_overlapping_service_areas(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "city",
                        "location_id": self.city.id,
                    },
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_accepts_sibling_neighborhoods(self):
        another_neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Another Neighborhood",
        )

        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="Repair a water pipe",
            description="The kitchen water pipe is leaking.",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
                {
                    "location_type": "neighborhood",
                    "location_id": another_neighborhood.id,
                },
            ],
            idempotency_key=uuid.uuid4(),
        )

        self.assertEqual(service_request.service_areas.count(), 2)

    def test_create_request_rejects_invalid_location_type(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "invalid",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_nonexistent_location(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": uuid.uuid4(),
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_empty_service_areas(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_empty_title(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="   ",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_empty_description(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="   ",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_missing_idempotency_key(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=None,
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_title_longer_than_200_characters(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="A" * 201,
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_accepts_title_with_200_characters(self):
        title = "A" * 200

        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title=title,
            description="The kitchen water pipe is leaking.",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=uuid.uuid4(),
        )

        self.assertEqual(service_request.title, title)

    def test_create_request_strips_title_and_description(self):
        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="  Repair a water pipe  ",
            description="  The kitchen water pipe is leaking.  ",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=uuid.uuid4(),
        )

        self.assertEqual(service_request.title, "Repair a water pipe")
        self.assertEqual(
            service_request.description,
            "The kitchen water pipe is leaking.",
        )

    def test_create_request_rejects_nonexistent_service(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=uuid.uuid4(),
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_inactive_service(self):
        self.service.is_active = False
        self.service.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)


    def test_create_request_rejects_none_description(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description=None,
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)


    def test_create_request_preserves_internal_description_formatting(self):
        description = (
            "The kitchen pipe is leaking.\n"
            "The leak is near the sink.\n"
            "Please inspect the connection."
        )

        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title="Repair a water pipe",
            description=description,
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=uuid.uuid4(),
        )

        self.assertEqual(service_request.description, description)

    def test_create_request_rejects_none_title(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title=None,
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)


    def test_create_request_accepts_title_with_surrounding_whitespace_at_limit(self):
        title = f"  {'A' * 200}  "

        service_request = create_service_request(
            customer=self.customer,
            service_id=self.service.id,
            title=title,
            description="The kitchen water pipe is leaking.",
            service_areas=[
                {
                    "location_type": "neighborhood",
                    "location_id": self.neighborhood.id,
                },
            ],
            idempotency_key=uuid.uuid4(),
        )

        self.assertEqual(service_request.title, "A" * 200)

    def test_create_request_rejects_missing_location_type(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)


    def test_create_request_rejects_missing_location_id(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)


    def test_create_request_rejects_duplicate_service_areas(self):
        area = {
            "location_type": "neighborhood",
            "location_id": self.neighborhood.id,
        }

        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id=self.service.id,
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[area, area],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_create_request_rejects_malformed_service_id(self):
        with self.assertRaises(ValidationError):
            create_service_request(
                customer=self.customer,
                service_id="invalid-uuid",
                title="Repair a water pipe",
                description="The kitchen water pipe is leaking.",
                service_areas=[
                    {
                        "location_type": "neighborhood",
                        "location_id": self.neighborhood.id,
                    },
                ],
                idempotency_key=uuid.uuid4(),
            )

        self.assertEqual(ServiceRequest.objects.count(), 0)

class ServiceRequestConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="concurrency-customer-001",
            first_name="Test",
            last_name="Customer",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.category = Category.objects.create(
            name="Concurrency Services",
            slug="concurrency-services",
        )

        self.service = Service.objects.create(
            category=self.category,
            name="Concurrency Service",
            slug="concurrency-service",
        )

        self.specialty = Specialty.objects.create(
            name="Concurrency Specialty",
            slug="concurrency-specialty",
        )

        ServiceSpecialty.objects.create(
            service=self.service,
            specialty=self.specialty,
        )

        self.country = Country.objects.create(
            name="Concurrency Country",
        )

        self.province = Province.objects.create(
            country=self.country,
            name="Concurrency Province",
        )

        self.county = County.objects.create(
            province=self.province,
            name="Concurrency County",
        )

        self.city = City.objects.create(
            county=self.county,
            name="Concurrency City",
        )

        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Concurrency Neighborhood",
        )

    def test_concurrent_requests_with_same_idempotency_key_create_one_request(self):
        idempotency_key = uuid.uuid4()

        service_areas = [
            {
                "location_type": "neighborhood",
                "location_id": self.neighborhood.id,
            },
        ]

        barrier = Barrier(2)
        original_validate = request_services._validate_service_areas

        def synchronized_validate(areas):
            validated_areas = original_validate(areas)

            # هر دو درخواست باید از بررسی اولیه کلید عبور کرده باشند.
            barrier.wait(timeout=10)

            return validated_areas

        def submit_request():
            close_old_connections()

            try:
                service_request = create_service_request(
                    customer=self.customer,
                    service_id=self.service.id,
                    title="Repair a water pipe",
                    description="The kitchen water pipe is leaking.",
                    service_areas=service_areas,
                    idempotency_key=idempotency_key,
                )

                return service_request.id

            finally:
                connections.close_all()

        with patch.object(
            request_services,
            "_validate_service_areas",
            side_effect=synchronized_validate,
        ):
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = [
                    executor.submit(submit_request),
                    executor.submit(submit_request),
                ]

                request_ids = [
                    future.result(timeout=20)
                    for future in futures
                ]

        # هر دو عملیات باید همان درخواست را برگردانند.
        self.assertEqual(request_ids[0], request_ids[1])

        # فقط یک درخواست باید در پایگاه داده ایجاد شده باشد.
        self.assertEqual(
            ServiceRequest.objects.filter(
                customer=self.customer,
                idempotency_key=idempotency_key,
            ).count(),
            1,
        )

        service_request = ServiceRequest.objects.get(
            id=request_ids[0],
        )

        # Snapshotها نیز نباید تکراری ایجاد شده باشند.
        self.assertEqual(service_request.specialties.count(), 1)
        self.assertEqual(service_request.service_areas.count(), 1)


class FinalAgreementServiceTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="agreement-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="agreement-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="agreement-other-specialist",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )
        UserRole.objects.create(
            user=self.other_specialist,
            role=UserRole.Role.SPECIALIST,
        )

        category = Category.objects.create(
            name="Agreement Services",
            slug="agreement-services",
        )
        service = Service.objects.create(
            category=category,
            name="Agreement Service",
            slug="agreement-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=service,
            title="Agreement test",
            description="Agreement description",
            service_name_snapshot=service.name,
            customer_name_snapshot="Test Customer",
            status=ServiceRequest.Status.IN_CONVERSATION,
            idempotency_key=uuid.uuid4(),
        )

        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.SELECTED,
        )

        self.conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.ACTIVE,
        )

    def test_customer_can_request_final_agreement(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        self.service_request.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.PENDING,
        )
        self.assertAlmostEqual(
            (agreement.expires_at - agreement.requested_at).total_seconds(),
            timedelta(hours=24).total_seconds(),
            delta=1,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.PENDING_FINAL_AGREEMENT,
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.specialist,
                event_type=Notification.EventType.FINAL_AGREEMENT_REQUESTED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )
    def test_another_customer_cannot_request_final_agreement(self):
        other_customer = User.objects.create_user(
            eitaa_user_id="agreement-unrelated-customer",
        )
        UserRole.objects.create(
            user=other_customer,
            role=UserRole.Role.CUSTOMER,
        )

        with self.assertRaises(ValidationError):
            request_final_agreement(
                other_customer,
                self.service_request.id,
                self.specialist.id,
            )

        self.assertEqual(
            FinalAgreement.objects.count(),
            0,
        )

    def test_unselected_specialist_cannot_be_assigned(self):
        with self.assertRaises(ValidationError):
            request_final_agreement(
                self.customer,
                self.service_request.id,
                self.other_specialist.id,
            )

        self.assertEqual(
            FinalAgreement.objects.count(),
            0,
        )

    def test_final_agreement_requires_active_conversation(self):
        self.conversation.status = Conversation.Status.CLOSED
        self.conversation.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            request_final_agreement(
                self.customer,
                self.service_request.id,
                self.specialist.id,
            )

        self.assertEqual(
            FinalAgreement.objects.count(),
            0,
        )

    def test_specialist_can_confirm_final_agreement(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        respond_to_final_agreement(
            self.specialist,
            agreement.id,
            True,
        )

        agreement.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.CONFIRMED,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )
        self.assertEqual(
            self.service_request.assigned_specialist,
            self.specialist,
        )
        self.assertIsNotNone(
            self.service_request.execution_deadline,
        )
        self.assertEqual(
            self.service_request.execution_deadline
            - agreement.responded_at,
            timedelta(days=7),
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_CONFIRMED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )

    def test_specialist_can_reject_final_agreement(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        respond_to_final_agreement(
            self.specialist,
            agreement.id,
            False,
            "Unable to provide the service.",
        )

        agreement.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.REJECTED,
        )
        self.assertEqual(
            agreement.response_reason,
            "Unable to provide the service.",
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_CONVERSATION,
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_REJECTED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )

    def test_other_specialist_cannot_respond(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        with self.assertRaises(ValidationError):
            respond_to_final_agreement(
                self.other_specialist,
                agreement.id,
                True,
            )

        agreement.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.PENDING,
        )

    def test_expired_agreement_is_not_confirmed(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        agreement.expires_at = timezone.now() - timedelta(minutes=1)
        agreement.save(update_fields=["expires_at"])

        respond_to_final_agreement(
            self.specialist,
            agreement.id,
            True,
        )

        agreement.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.EXPIRED,
        )
        self.assertIsNone(
            self.service_request.assigned_specialist,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_CONVERSATION,
        )
        notification = Notification.objects.get(
            user=self.customer,
            event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
            related_object_id=agreement.id,
            deduplication_key=f"final_agreement_expired:{agreement.id}",
        )

        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )

        self.assertIsNotNone(notification)

        expired_count = expire_final_agreements()

        self.assertEqual(expired_count, 0)

        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )
        notification = Notification.objects.get(
            user=self.customer,
            event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
            related_object_id=agreement.id,
            deduplication_key=f"final_agreement_expired:{agreement.id}",
        )

        self.assertIsNotNone(notification)

        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )

        expired_count = expire_final_agreements()

        self.assertEqual(expired_count, 0)

        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )

    def test_expire_final_agreements_restores_request_status(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        agreement.expires_at = timezone.now() - timedelta(minutes=1)
        agreement.save(update_fields=["expires_at"])

        expired_count = expire_final_agreements()

        agreement.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(expired_count, 1)
        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.EXPIRED,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_CONVERSATION,
        )

        notification = Notification.objects.get(
            user=self.customer,
            event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
            related_object_id=agreement.id,
        )

        self.assertEqual(
            notification.deduplication_key,
            f"final_agreement_expired:{agreement.id}",
        )

        second_expired_count = expire_final_agreements()

        self.assertEqual(second_expired_count, 0)

        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
                related_object_id=agreement.id,
            ).count(),
            1,
        )
    def test_expiration_returns_request_to_active_without_active_conversation(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        self.conversation.status = Conversation.Status.CLOSED
        self.conversation.save(update_fields=["status"])

        agreement.expires_at = timezone.now() - timedelta(minutes=1)
        agreement.save(update_fields=["expires_at"])

        expire_final_agreements()

        self.service_request.refresh_from_db()

        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_request_status_history_is_created(self):
        agreement = request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        respond_to_final_agreement(
            self.specialist,
            agreement.id,
            True,
        )

        history = list(
            RequestStatusHistory.objects.filter(
                service_request=self.service_request,
            ).order_by("created_at")
        )

        self.assertEqual(len(history), 2)
        self.assertEqual(
            history[0].to_status,
            ServiceRequest.Status.PENDING_FINAL_AGREEMENT,
        )
        self.assertEqual(
            history[1].to_status,
            ServiceRequest.Status.IN_PROGRESS,
        )

    def test_duplicate_pending_agreement_is_rejected(self):
        request_final_agreement(
            self.customer,
            self.service_request.id,
            self.specialist.id,
        )

        with self.assertRaises(ValidationError):
            request_final_agreement(
                self.customer,
                self.service_request.id,
                self.specialist.id,
            )

        self.assertEqual(
            FinalAgreement.objects.filter(
                status=FinalAgreement.Status.PENDING,
            ).count(),
            1,
        )

class ServiceRequestAPITests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="request-api-customer",
            first_name="API",
            last_name="Customer",
        )
        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.category = Category.objects.create(
            name="API Services",
            slug="api-services",
        )
        self.service = Service.objects.create(
            category=self.category,
            name="API Plumbing",
            slug="api-plumbing",
        )

        self.country = Country.objects.create(name="API Country")
        self.province = Province.objects.create(
            country=self.country,
            name="API Province",
        )
        self.county = County.objects.create(
            province=self.province,
            name="API County",
        )
        self.city = City.objects.create(
            county=self.county,
            name="API City",
        )
        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="API Neighborhood",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.customer)

        self.url = reverse("requests:request-list-create")

    def get_valid_payload(self):
        return {
            "service_id": str(self.service.id),
            "title": "Repair a water pipe",
            "description": "The kitchen water pipe is leaking.",
            "idempotency_key": str(uuid.uuid4()),
            "service_areas": [
                {
                    "location_type": "neighborhood",
                    "location_id": str(self.neighborhood.id),
                },
            ],
        }

    def test_customer_can_create_service_request_through_api(self):
        response = self.client.post(
            self.url,
            self.get_valid_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(ServiceRequest.objects.count(), 1)

        service_request = ServiceRequest.objects.get()

        self.assertEqual(service_request.customer, self.customer)
        self.assertEqual(
            response.data["id"],
            str(service_request.id),
        )
        self.assertEqual(
            response.data["service_name_snapshot"],
            self.service.name,
        )
        self.assertEqual(
            response.data["title"],
            "Repair a water pipe",
        )
        self.assertEqual(
            response.data["status"],
            ServiceRequest.Status.ACTIVE,
        )
        self.assertEqual(len(response.data["service_areas"]), 1)
        self.assertEqual(
            response.data["service_areas"][0]["location_type"],
            "neighborhood",
        )
        self.assertEqual(
            response.data["service_areas"][0]["location_name_snapshot"],
            self.neighborhood.name,
        )

    def test_customer_request_creation_is_idempotent_through_api(self):
        payload = self.get_valid_payload()

        first_response = self.client.post(
            self.url,
            payload,
            format="json",
        )
        second_response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 201)
        self.assertEqual(
            first_response.data["id"],
            second_response.data["id"],
        )
        self.assertEqual(ServiceRequest.objects.count(), 1)

    def test_request_creation_is_rejected_without_customer_role(self):
        self.customer.roles.all().delete()

        response = self.client.post(
            self.url,
            self.get_valid_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_request_creation_is_rejected_for_invalid_service_area(self):
        payload = self.get_valid_payload()
        payload["service_areas"][0]["location_id"] = str(uuid.uuid4())

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_request_creation_is_rejected_when_required_field_is_missing(self):
        payload = self.get_valid_payload()
        del payload["idempotency_key"]

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(ServiceRequest.objects.count(), 0)

    def test_customer_can_list_own_requests_through_api(self):
        payload = self.get_valid_payload()

        create_response = self.client.post(
            self.url,
            payload,
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            create_response.data["id"],
        )

    def test_customer_cannot_list_another_customers_requests(self):
        other_customer = User.objects.create_user(
            eitaa_user_id="request-api-other-customer",
        )
        UserRole.objects.create(
            user=other_customer,
            role=UserRole.Role.CUSTOMER,
        )

        ServiceRequest.objects.create(
            customer=other_customer,
            service=self.service,
            title="Another customer's request",
            description="Private request",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Other Customer",
            idempotency_key=uuid.uuid4(),
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_anonymous_user_cannot_create_or_list_requests(self):
        self.client.force_authenticate(user=None)

        get_response = self.client.get(self.url)
        post_response = self.client.post(
            self.url,
            self.get_valid_payload(),
            format="json",
        )

        self.assertIn(get_response.status_code, [401, 403])
        self.assertIn(post_response.status_code, [401, 403])
        self.assertEqual(ServiceRequest.objects.count(), 0)

class RequestCompletionCancellationAPITests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="resolution-api-customer",
        )
        self.other_customer = User.objects.create_user(
            eitaa_user_id="resolution-api-other-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="resolution-api-specialist",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.other_customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )

        category = Category.objects.create(
            name="Resolution API Services",
            slug="resolution-api-services",
        )
        self.service = Service.objects.create(
            category=category,
            name="Resolution API Service",
            slug="resolution-api-service",
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.customer)

    def create_request(self, request_status):
        return ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="Resolution API test",
            description="Resolution API description",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="API Test Customer",
            status=request_status,
            assigned_specialist=self.specialist,
            idempotency_key=uuid.uuid4(),
        )

    def get_complete_url(self, service_request):
        return reverse(
            "requests:request-complete",
            kwargs={"request_id": service_request.id},
        )

    def get_cancel_url(self, service_request):
        return reverse(
            "requests:request-cancel",
            kwargs={"request_id": service_request.id},
        )

    def test_customer_can_complete_request_through_api(self):
        service_request = self.create_request(
            ServiceRequest.Status.IN_PROGRESS,
        )

        response = self.client.post(
            self.get_complete_url(service_request),
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["id"],
            str(service_request.id),
        )
        self.assertEqual(
            response.data["status"],
            ServiceRequest.Status.COMPLETED,
        )

        service_request.refresh_from_db()
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.COMPLETED,
        )

    def test_customer_can_cancel_request_through_api(self):
        service_request = self.create_request(
            ServiceRequest.Status.ACTIVE,
        )

        response = self.client.post(
            self.get_cancel_url(service_request),
            {"reason": "No longer needed"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["id"],
            str(service_request.id),
        )
        self.assertEqual(
            response.data["status"],
            ServiceRequest.Status.CANCELLED,
        )

        service_request.refresh_from_db()
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.CANCELLED,
        )

    def test_another_customer_cannot_complete_or_cancel_request(self):
        service_request = self.create_request(
            ServiceRequest.Status.IN_PROGRESS,
        )

        self.client.force_authenticate(
            user=self.other_customer,
        )

        complete_response = self.client.post(
            self.get_complete_url(service_request),
            format="json",
        )
        cancel_response = self.client.post(
            self.get_cancel_url(service_request),
            {"reason": "Unauthorized"},
            format="json",
        )

        self.assertEqual(complete_response.status_code, 400)
        self.assertEqual(cancel_response.status_code, 400)

        service_request.refresh_from_db()
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )
    def test_specialist_cannot_complete_or_cancel_request(self):
        service_request = self.create_request(
            ServiceRequest.Status.IN_PROGRESS,
        )

        self.client.force_authenticate(
            user=self.specialist,
        )

        complete_response = self.client.post(
            self.get_complete_url(service_request),
            format="json",
        )
        cancel_response = self.client.post(
            self.get_cancel_url(service_request),
            {"reason": "Unauthorized cancellation"},
            format="json",
        )

        self.assertEqual(
            complete_response.status_code,
            400,
        )
        self.assertEqual(
            cancel_response.status_code,
            400,
        )

        service_request.refresh_from_db()

        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )
    def test_request_cannot_be_completed_from_invalid_status_through_api(self):
        service_request = self.create_request(
            ServiceRequest.Status.ACTIVE,
        )

        response = self.client.post(
            self.get_complete_url(service_request),
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        service_request.refresh_from_db()
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_terminal_request_cannot_be_cancelled_through_api(self):
        service_request = self.create_request(
            ServiceRequest.Status.COMPLETED,
        )

        response = self.client.post(
            self.get_cancel_url(service_request),
            {"reason": "Try to cancel"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        service_request.refresh_from_db()
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.COMPLETED,
        )

    def test_anonymous_user_cannot_complete_or_cancel_request(self):
        service_request = self.create_request(
            ServiceRequest.Status.IN_PROGRESS,
        )

        self.client.force_authenticate(user=None)

        complete_response = self.client.post(
            self.get_complete_url(service_request),
            format="json",
        )
        cancel_response = self.client.post(
            self.get_cancel_url(service_request),
            {"reason": "Anonymous cancellation"},
            format="json",
        )

        self.assertIn(complete_response.status_code, [401, 403])
        self.assertIn(cancel_response.status_code, [401, 403])

        service_request.refresh_from_db()
        self.assertEqual(
            service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )

class SpecialistRequestListAPITests(TestCase):
    def setUp(self):
        from apps.profiles.models import (
            SpecialistProfile,
            SpecialistSpecialty,
            SpecialistServiceArea,
        )

        self.customer = User.objects.create_user(
            eitaa_user_id="specialist-api-customer",
        )
        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.category = Category.objects.create(
            name="Specialist API Services",
            slug="specialist-api-services",
        )
        self.service = Service.objects.create(
            category=self.category,
            name="Specialist API Service",
            slug="specialist-api-service",
        )

        self.specialty = Specialty.objects.create(
            name="Specialist API Specialty",
            slug="specialist-api-specialty",
        )

        self.country = Country.objects.create(
            name="Specialist API Country",
        )
        self.province = Province.objects.create(
            country=self.country,
            name="Specialist API Province",
        )
        self.county = County.objects.create(
            province=self.province,
            name="Specialist API County",
        )
        self.city = City.objects.create(
            county=self.county,
            name="Specialist API City",
        )
        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Specialist API Neighborhood",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="Specialist API request",
            description="Request for specialist matching.",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

        RequestSpecialty.objects.create(
            service_request=self.service_request,
            specialty=self.specialty,
            specialty_name_snapshot=self.specialty.name,
        )

        RequestServiceArea.objects.create(
            service_request=self.service_request,
            location_type="neighborhood",
            location_id=self.neighborhood.id,
            location_name_snapshot=self.neighborhood.name,
        )

        self.specialist = User.objects.create_user(
            eitaa_user_id="specialist-api-matching",
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )

        self.specialist_profile = SpecialistProfile.objects.create(
            user=self.specialist,
        )

        SpecialistSpecialty.objects.create(
            profile=self.specialist_profile,
            specialty=self.specialty,
        )

        SpecialistServiceArea.objects.create(
            profile=self.specialist_profile,
            location_type="city",
            location_id=self.city.id,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.specialist)

        self.url = reverse("requests:request-list-create")

    def test_matching_specialist_can_list_service_request(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            str(self.service_request.id),
        )

    def test_specialist_without_matching_specialty_cannot_see_request(self):
        from apps.profiles.models import SpecialistSpecialty

        other_specialty = Specialty.objects.create(
            name="Unrelated API Specialty",
            slug="unrelated-api-specialty",
        )

        SpecialistSpecialty.objects.filter(
            profile=self.specialist_profile,
        ).delete()

        SpecialistSpecialty.objects.create(
            profile=self.specialist_profile,
            specialty=other_specialty,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_specialist_outside_service_area_cannot_see_request(self):
        from apps.profiles.models import SpecialistServiceArea

        second_city = City.objects.create(
            county=self.county,
            name="Specialist API Second City",
        )

        SpecialistServiceArea.objects.filter(
            profile=self.specialist_profile,
        ).delete()

        SpecialistServiceArea.objects.create(
            profile=self.specialist_profile,
            location_type="city",
            location_id=second_city.id,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_specialist_who_accepts_out_of_area_requests_can_see_request(self):
        self.specialist_profile.accept_out_of_area_requests = True
        self.specialist_profile.save(
            update_fields=["accept_out_of_area_requests"],
        )

        from apps.profiles.models import SpecialistServiceArea

        SpecialistServiceArea.objects.all().delete()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

    def test_specialist_cannot_see_inactive_request(self):
        self.service_request.status = ServiceRequest.Status.CANCELLED
        self.service_request.save(update_fields=["status"])

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_user_without_specialist_or_customer_role_cannot_list_requests(self):
        user = User.objects.create_user(
            eitaa_user_id="specialist-api-no-role",
        )
        self.client.force_authenticate(user=user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

class FinalAgreementAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.customer = User.objects.create_user(
            eitaa_user_id="api-agreement-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="api-agreement-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="api-agreement-other-specialist",
        )
        self.other_customer = User.objects.create_user(
            eitaa_user_id="api-agreement-other-customer",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.other_customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )
        UserRole.objects.create(
            user=self.other_specialist,
            role=UserRole.Role.SPECIALIST,
        )

        category = Category.objects.create(
            name="API Agreement Services",
            slug="api-agreement-services",
        )
        self.service = Service.objects.create(
            category=category,
            name="API Agreement Service",
            slug="api-agreement-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="API agreement request",
            description="API agreement description",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="API Customer",
            status=ServiceRequest.Status.IN_CONVERSATION,
            idempotency_key=uuid.uuid4(),
        )

        self.offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.SELECTED,
        )

        self.conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.ACTIVE,
        )

        self.list_url = reverse(
            "requests:final-agreement-list-create",
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def create_agreement(self):
        return request_final_agreement(
            customer=self.customer,
            service_request_id=self.service_request.pk,
            specialist_id=self.specialist.pk,
        )

    def response_url(self, agreement):
        return reverse(
            "requests:final-agreement-respond",
            kwargs={"agreement_id": agreement.pk},
        )

    def test_anonymous_user_cannot_list_agreements(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_anonymous_user_cannot_create_agreement(self):
        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_customer_can_create_final_agreement(self):
        self.authenticate(self.customer)

        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            FinalAgreement.objects.count(),
            1,
        )

        agreement = FinalAgreement.objects.get()

        self.assertEqual(
            agreement.service_request,
            self.service_request,
        )
        self.assertEqual(
            agreement.specialist,
            self.specialist,
        )
        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.PENDING,
        )

        self.service_request.refresh_from_db()

        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.PENDING_FINAL_AGREEMENT,
        )

    def test_another_customer_cannot_create_agreement(self):
        self.authenticate(self.other_customer)

        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            FinalAgreement.objects.count(),
            0,
        )

    def test_user_sees_only_own_agreements(self):
        own_agreement = self.create_agreement()

        other_request = ServiceRequest.objects.create(
            customer=self.other_customer,
            service=self.service,
            title="Other agreement request",
            description="Other description",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Other Customer",
            status=ServiceRequest.Status.IN_CONVERSATION,
            idempotency_key=uuid.uuid4(),
        )

        other_agreement = FinalAgreement.objects.create(
            service_request=other_request,
            specialist=self.other_specialist,
            expires_at=timezone.now() + timedelta(hours=24),
        )

        self.authenticate(self.customer)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"] for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(own_agreement.pk)},
        )
        self.assertNotIn(
            str(other_agreement.pk),
            returned_ids,
        )
    def test_specialist_sees_only_own_agreements(self):
        own_agreement = self.create_agreement()

        other_request = ServiceRequest.objects.create(
            customer=self.other_customer,
            service=self.service,
            title="Other specialist agreement request",
            description="Other description",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Other Customer",
            status=ServiceRequest.Status.IN_CONVERSATION,
            idempotency_key=uuid.uuid4(),
        )

        other_agreement = FinalAgreement.objects.create(
            service_request=other_request,
            specialist=self.other_specialist,
            expires_at=timezone.now() + timedelta(hours=24),
        )

        self.authenticate(self.specialist)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"] for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(own_agreement.pk)},
        )
        self.assertNotIn(
            str(other_agreement.pk),
            returned_ids,
        )
    def test_api_specialist_can_confirm_final_agreement(self):
        agreement = self.create_agreement()
        self.authenticate(self.specialist)

        response = self.client.post(
            self.response_url(agreement),
            {"confirmed": True},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        agreement.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.CONFIRMED,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )
        self.assertEqual(
            self.service_request.assigned_specialist,
            self.specialist,
        )
        self.assertIsNotNone(
            self.service_request.execution_deadline,
        )

    def test_api_specialist_can_reject_final_agreement(self):
        agreement = self.create_agreement()
        self.authenticate(self.specialist)

        response = self.client.post(
            self.response_url(agreement),
            {
                "confirmed": False,
                "reason": "Unable to provide the service.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        agreement.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.REJECTED,
        )
        self.assertEqual(
            agreement.response_reason,
            "Unable to provide the service.",
        )
        self.assertIsNotNone(agreement.responded_at)

    def test_other_specialist_cannot_respond(self):
        agreement = self.create_agreement()
        self.authenticate(self.other_specialist)

        response = self.client.post(
            self.response_url(agreement),
            {"confirmed": True},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        agreement.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.PENDING,
        )

    def test_customer_cannot_respond_to_agreement(self):
        agreement = self.create_agreement()
        self.authenticate(self.customer)

        response = self.client.post(
            self.response_url(agreement),
            {"confirmed": True},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_invalid_confirmation_value_is_rejected(self):
        agreement = self.create_agreement()
        self.authenticate(self.specialist)

        response = self.client.post(
            self.response_url(agreement),
            {"confirmed": "invalid"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        agreement.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.PENDING,
        )

    def test_specialist_cannot_respond_to_expired_agreement(self):
        agreement = self.create_agreement()

        agreement.expires_at = timezone.now() - timedelta(minutes=1)
        agreement.save(update_fields=["expires_at"])

        self.authenticate(self.specialist)

        response = self.client.post(
            self.response_url(agreement),
            {"confirmed": True},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        agreement.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            agreement.status,
            FinalAgreement.Status.EXPIRED,
        )
        self.assertIsNone(
            self.service_request.assigned_specialist,
        )
        self.assertNotEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )

    def test_duplicate_pending_agreement_is_rejected_by_api(self):
        self.create_agreement()
        self.authenticate(self.customer)

        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            FinalAgreement.objects.filter(
                service_request=self.service_request,
                status=FinalAgreement.Status.PENDING,
            ).count(),
            1,
        )


class RequestCompletionAndCancellationTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="resolution-customer",
        )
        self.other_customer = User.objects.create_user(
            eitaa_user_id="resolution-other-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="resolution-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="resolution-other-specialist",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.other_customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )
        UserRole.objects.create(
            user=self.other_specialist,
            role=UserRole.Role.SPECIALIST,
        )

        category = Category.objects.create(
            name="Resolution Services",
            slug="resolution-services",
        )
        self.service = Service.objects.create(
            category=category,
            name="Resolution Service",
            slug="resolution-service",
        )

        self.service_request = self.create_request(
            ServiceRequest.Status.IN_PROGRESS
        )

    def create_request(self, request_status):
        return ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="Resolution test",
            description="Resolution description",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Test Customer",
            status=request_status,
            idempotency_key=uuid.uuid4(),
        )

    def test_only_owner_customer_can_complete_request(self):
        with self.assertRaises(ValidationError):
            request_services.complete_service_request(
                self.other_customer,
                self.service_request.id,
            )

        with self.assertRaises(ValidationError):
            request_services.complete_service_request(
                self.specialist,
                self.service_request.id,
            )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )

    def test_request_can_only_be_completed_from_in_progress(self):
        self.service_request.status = ServiceRequest.Status.ACTIVE
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            request_services.complete_service_request(
                self.customer,
                self.service_request.id,
            )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_customer_can_complete_request(self):
        conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.ACTIVE,
        )

        active_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            status=Offer.Status.ACTIVE,
        )

        selected_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.SELECTED,
        )

        self.service_request.assigned_specialist = self.specialist
        self.service_request.save(
            update_fields=["assigned_specialist"]
        )

        request_services.complete_service_request(
            self.customer,
            self.service_request.id,
        )

        self.service_request.refresh_from_db()
        conversation.refresh_from_db()
        active_offer.refresh_from_db()
        selected_offer.refresh_from_db()

        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.COMPLETED,
        )
        self.assertEqual(
            conversation.status,
            Conversation.Status.CLOSED,
        )
        self.assertEqual(
            active_offer.status,
            Offer.Status.INACTIVE,
        )
        self.assertEqual(
            selected_offer.status,
            Offer.Status.SELECTED,
        )
        self.assertTrue(
            RequestStatusHistory.objects.filter(
                service_request=self.service_request,
                to_status=ServiceRequest.Status.COMPLETED,
                changed_by=self.customer,
            ).exists()
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.specialist,
                event_type=Notification.EventType.REQUEST_COMPLETED,
                related_object_id=self.service_request.id,
            ).count(),
            1,
        )

        self.assertFalse(
            Notification.objects.filter(
                user=self.other_specialist,
                event_type=Notification.EventType.REQUEST_COMPLETED,
                related_object_id=self.service_request.id,
            ).exists()
        )

    def test_cannot_complete_already_completed_request(self):
        self.service_request.status = ServiceRequest.Status.COMPLETED
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            request_services.complete_service_request(
                self.customer,
                self.service_request.id,
            )

    def test_only_owner_customer_can_cancel_request(self):
        with self.assertRaises(ValidationError):
            request_services.cancel_service_request(
                self.other_customer,
                self.service_request.id,
            )

        with self.assertRaises(ValidationError):
            request_services.cancel_service_request(
                self.specialist,
                self.service_request.id,
            )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_PROGRESS,
        )

    def test_customer_can_cancel_all_allowed_statuses(self):
        allowed_statuses = [
            ServiceRequest.Status.ACTIVE,
            ServiceRequest.Status.IN_CONVERSATION,
            ServiceRequest.Status.PENDING_FINAL_AGREEMENT,
            ServiceRequest.Status.IN_PROGRESS,
        ]

        for index, request_status in enumerate(allowed_statuses):
            with self.subTest(status=request_status):
                service_request = self.create_request(request_status)

                result = request_services.cancel_service_request(
                    self.customer,
                    service_request.id,
                )

                self.assertEqual(
                    result.status,
                    ServiceRequest.Status.CANCELLED,
                )

                service_request.refresh_from_db()
                self.assertEqual(
                    service_request.status,
                    ServiceRequest.Status.CANCELLED,
                )

    @patch(
        "apps.notifications.services.create_notification",
        side_effect=RuntimeError("Notification service failed."),
    )
    def test_cancel_request_succeeds_when_notification_fails(
        self,
        mock_create_notification,
    ):
        self.service_request.assigned_specialist = self.specialist
        self.service_request.save(
            update_fields=["assigned_specialist"]
        )

        with self.assertLogs(
            "apps.notifications.services",
            level="ERROR",
        ):
            result = request_services.cancel_service_request(
                self.customer,
                self.service_request.id,
                reason="Test cancellation",
            )

        self.service_request.refresh_from_db()

        self.assertEqual(
            result.status,
            ServiceRequest.Status.CANCELLED,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.CANCELLED,
        )

        self.assertTrue(
            RequestStatusHistory.objects.filter(
                service_request=self.service_request,
                to_status=ServiceRequest.Status.CANCELLED,
                changed_by=self.customer,
            ).exists()
        )

        mock_create_notification.assert_called()

    def test_cannot_cancel_terminal_request(self):
        self.service_request.status = ServiceRequest.Status.COMPLETED
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            request_services.cancel_service_request(
                self.customer,
                self.service_request.id,
            )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.COMPLETED,
        )

    def test_cancellation_closes_conversations_and_deactivates_offers(self):
        active_conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.ACTIVE,
        )

        pending_conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            requested_by=self.customer,
            status=Conversation.Status.PENDING,
        )

        active_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            status=Offer.Status.ACTIVE,
        )

        selected_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.SELECTED,
        )

        now = timezone.now()
        pending_agreement = FinalAgreement.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=FinalAgreement.Status.PENDING,
            requested_at=now,
            expires_at=now + timedelta(hours=24),
        )

        request_services.cancel_service_request(
            self.customer,
            self.service_request.id,
            reason="لغو برای تست",
        )

        self.service_request.refresh_from_db()
        active_conversation.refresh_from_db()
        pending_conversation.refresh_from_db()
        active_offer.refresh_from_db()
        selected_offer.refresh_from_db()
        pending_agreement.refresh_from_db()

        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.CANCELLED,
        )
        self.assertEqual(
            active_conversation.status,
            Conversation.Status.CLOSED,
        )
        self.assertEqual(
            pending_conversation.status,
            Conversation.Status.CLOSED,
        )
        self.assertEqual(
            active_offer.status,
            Offer.Status.INACTIVE,
        )
        self.assertEqual(
            selected_offer.status,
            Offer.Status.SELECTED,
        )
        self.assertEqual(
            pending_agreement.status,
            FinalAgreement.Status.EXPIRED,
        )
        self.assertIsNotNone(pending_agreement.responded_at)

        self.assertTrue(
            RequestStatusHistory.objects.filter(
                service_request=self.service_request,
                to_status=ServiceRequest.Status.CANCELLED,
                changed_by=self.customer,
            ).exists()
        )

        self.assertTrue(
            RequestResolutionHistory.objects.filter(
                service_request=self.service_request,
                action=RequestResolutionHistory.Action.CANCELLED,
                performed_by=self.customer,
            ).exists()
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.specialist,
                event_type=Notification.EventType.REQUEST_CANCELLED,
                related_object_id=self.service_request.id,
            ).count(),
            1,
        )

        self.assertEqual(
            Notification.objects.filter(
                user=self.other_specialist,
                event_type=Notification.EventType.REQUEST_CANCELLED,
                related_object_id=self.service_request.id,
            ).count(),
            1,
        )

        self.assertEqual(
            Notification.objects.filter(
                event_type=Notification.EventType.REQUEST_CANCELLED,
                related_object_id=self.service_request.id,
            ).count(),
            2,
        )

class SpecialistPermissionGrantAPITests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="permission-api-customer",
        )
        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.specialist = User.objects.create_user(
            eitaa_user_id="permission-api-specialist",
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )

        self.category = Category.objects.create(
            name="Permission API Category",
            slug="permission-api-category",
        )
        self.service = Service.objects.create(
            category=self.category,
            name="Permission API Service",
            slug="permission-api-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="Permission API Request",
            description="Test request for specialist permission.",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Test Customer",
            status=ServiceRequest.Status.ACTIVE,
            idempotency_key=uuid.uuid4(),
        )

        self.url = reverse(
            "requests:specialist-permission-grant",
            args=[self.service_request.id],
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.customer)

    def grant_permission(self, specialist=None):
        specialist = specialist or self.specialist

        return self.client.post(
            self.url,
            {
                "specialist_id": str(specialist.id),
            },
            format="json",
        )

    def test_customer_can_grant_permission_to_previous_specialist(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        response = self.grant_permission()

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["created"])

        permission = RequestSpecialistPermission.objects.get(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(permission.granted_by, self.customer)

        self.assertTrue(
            request_services.can_view_request_images(
                self.specialist,
                self.service_request,
            )
        )

    def test_granting_permission_twice_does_not_create_duplicates(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        first_response = self.grant_permission()
        second_response = self.grant_permission()

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 200)
        self.assertFalse(second_response.data["created"])

        self.assertEqual(
            RequestSpecialistPermission.objects.filter(
                service_request=self.service_request,
                specialist=self.specialist,
            ).count(),
            1,
        )

    def test_customer_cannot_grant_permission_without_previous_interaction(self):
        response = self.grant_permission()

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            RequestSpecialistPermission.objects.filter(
                service_request=self.service_request,
                specialist=self.specialist,
            ).exists()
        )

    def test_another_customer_cannot_grant_permission(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        another_customer = User.objects.create_user(
            eitaa_user_id="permission-api-other-customer",
        )
        UserRole.objects.create(
            user=another_customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.client.force_authenticate(user=another_customer)

        response = self.grant_permission()

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            RequestSpecialistPermission.objects.filter(
                service_request=self.service_request,
                specialist=self.specialist,
            ).exists()
        )

    def test_permission_cannot_be_granted_for_inactive_request(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.service_request.status = ServiceRequest.Status.CANCELLED
        self.service_request.save(update_fields=["status"])

        response = self.grant_permission()

        self.assertEqual(response.status_code, 400)

    def test_permission_cannot_be_granted_to_inactive_specialist(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.specialist.is_active = False
        self.specialist.save(update_fields=["is_active"])

        response = self.grant_permission()

        self.assertEqual(response.status_code, 400)

    def test_permission_cannot_be_granted_to_user_without_specialist_role(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        another_user = User.objects.create_user(
            eitaa_user_id="permission-api-no-role",
        )

        response = self.grant_permission(another_user)

        self.assertEqual(response.status_code, 400)

    def test_user_without_customer_role_cannot_grant_permission(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.client.force_authenticate(user=self.specialist)

        response = self.grant_permission()

        self.assertEqual(response.status_code, 400)

    def test_anonymous_user_cannot_grant_permission(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.client.force_authenticate(user=None)

        response = self.grant_permission()

        self.assertEqual(response.status_code, 403)
