from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


MAX_REQUEST_IMAGE_SIZE = 5 * 1024 * 1024

ALLOWED_REQUEST_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def validate_request_image_size(image):
    if image.size > MAX_REQUEST_IMAGE_SIZE:
        raise ValidationError(
            "Image size must not exceed 5 MB."
        )


def validate_request_image_format(image):
    try:
        image.seek(0)

        with Image.open(image) as opened_image:
            if opened_image.format not in ALLOWED_REQUEST_IMAGE_FORMATS:
                raise ValidationError(
                    "Only JPEG, PNG, and WebP images are allowed."
                )

            opened_image.verify()

    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValidationError("The uploaded file is not a valid image.")

    finally:
        image.seek(0)

MAX_REQUEST_IMAGE_WIDTH = 2560
MAX_REQUEST_IMAGE_HEIGHT = 2560

def validate_request_image_dimensions(image):
    try:
        image.seek(0)

        with Image.open(image) as opened_image:
            width, height = opened_image.size

            if (
                width > MAX_REQUEST_IMAGE_WIDTH
                or height > MAX_REQUEST_IMAGE_HEIGHT
            ):
                raise ValidationError(
                    "Image dimensions must not exceed 2560 × 2560 pixels."
                )

    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValidationError("The uploaded file is not a valid image.")

    finally:
        image.seek(0)