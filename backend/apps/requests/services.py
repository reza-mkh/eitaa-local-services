
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from apps.requests.models import RequestImage, ServiceRequest
from apps.requests.models import RequestResolutionHistory
from apps.accounts.models import UserRole
from apps.catalog.models import Service, ServiceSpecialty
from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)
from apps.requests.models import (
    RequestImage,
    RequestServiceArea,
    RequestSpecialistPermission,
    RequestSpecialty,
    ServiceRequest,
)
from datetime import timedelta

from django.utils import timezone

from apps.conversations.models import Conversation
from apps.offers.models import Offer
from apps.requests.models import FinalAgreement, RequestStatusHistory
from apps.notifications.services import create_notification_safely
from apps.notifications.models import Notification

LOCATION_MODELS = {
    "country": Country,
    "province": Province,
    "county": County,
    "city": City,
    "neighborhood": Neighborhood,
}


def _get_active_location_path(location_type, location_id):
    model = LOCATION_MODELS.get(location_type)

    if model is None:
        raise ValidationError("Invalid location type.")

    try:
        location = model.objects.get(pk=location_id)
    except model.DoesNotExist:
        raise ValidationError("The selected location does not exist.")

    path = {}

    while location is not None:
        if not location.is_active:
            raise ValidationError(
                "The selected location or one of its parent locations is inactive."
            )

        if isinstance(location, Neighborhood):
            path["neighborhood"] = location.id
            location = location.city

        elif isinstance(location, City):
            path["city"] = location.id
            location = location.county

        elif isinstance(location, County):
            path["county"] = location.id
            location = location.province

        elif isinstance(location, Province):
            path["province"] = location.id
            location = location.country

        elif isinstance(location, Country):
            path["country"] = location.id
            location = None

    return path


def _validate_service_areas(service_areas):
    if not service_areas:
        raise ValidationError("At least one service area is required.")

    validated_areas = []
    paths = []

    for area in service_areas:
        location_type = area.get("location_type")
        location_id = area.get("location_id")

        if not location_type or not location_id:
            raise ValidationError("Invalid service area.")

        path = _get_active_location_path(
            location_type,
            location_id,
        )

        for existing_path in paths:
            existing_is_parent = (
                len(existing_path) <= len(path)
                and all(
                    path.get(key) == value
                    for key, value in existing_path.items()
                )
            )

            new_is_parent = (
                len(path) <= len(existing_path)
                and all(
                    existing_path.get(key) == value
                    for key, value in path.items()
                )
            )

            if existing_is_parent or new_is_parent:
                raise ValidationError(
                    "Overlapping service areas are not allowed."
                )

        paths.append(path)

        model = LOCATION_MODELS[location_type]
        location = model.objects.get(pk=location_id)

        validated_areas.append(
            {
                "location_type": location_type,
                "location_id": location_id,
                "location_name_snapshot": location.name,
            }
        )

    return validated_areas


@transaction.atomic
def create_service_request(
    customer,
    service_id,
    title,
    description,
    service_areas,
    idempotency_key,
):
    if not customer or not customer.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not customer.is_active:
        raise ValidationError("Your account is inactive.")

    if not UserRole.objects.filter(
        user=customer,
        role=UserRole.Role.CUSTOMER,
    ).exists():
        raise ValidationError("Customer role is required.")

    if not title or not title.strip():
        raise ValidationError("Request title is required.")

    title = title.strip()

    if len(title) > 200:
        raise ValidationError("Request title cannot exceed 200 characters.")

    if not description or not description.strip():
        raise ValidationError("Request description is required.")

    description = description.strip()

    if not idempotency_key:
        raise ValidationError("Idempotency key is required.")

    existing_request = ServiceRequest.objects.filter(
        customer=customer,
        idempotency_key=idempotency_key,
    ).first()

    if existing_request:
        return existing_request

    try:
        service = Service.objects.select_related(
            "category",
        ).get(
            pk=service_id,
            is_active=True,
            category__is_active=True,
        )
    except Service.DoesNotExist:
        raise ValidationError("The selected service is unavailable.")

    validated_areas = _validate_service_areas(service_areas)

    customer_name = (
        f"{customer.first_name} {customer.last_name}"
    ).strip()

    if not customer_name:
        customer_name = customer.eitaa_username or customer.eitaa_user_id

    try:
        with transaction.atomic():
            service_request = ServiceRequest.objects.create(
                customer=customer,
                service=service,
                title=title,
                description=description,
                service_name_snapshot=service.name,
                customer_name_snapshot=customer_name,
                status=ServiceRequest.Status.ACTIVE,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_request = ServiceRequest.objects.filter(
            customer=customer,
            idempotency_key=idempotency_key,
        ).first()

        if existing_request:
            return existing_request

        raise

    specialties = ServiceSpecialty.objects.filter(
        service=service,
        specialty__is_active=True,
    ).select_related("specialty")

    RequestSpecialty.objects.bulk_create(
        [
            RequestSpecialty(
                service_request=service_request,
                specialty=item.specialty,
                specialty_name_snapshot=item.specialty.name,
            )
            for item in specialties
        ]
    )

    RequestServiceArea.objects.bulk_create(
        [
            RequestServiceArea(
                service_request=service_request,
                location_type=area["location_type"],
                location_id=area["location_id"],
                location_name_snapshot=area["location_name_snapshot"],
            )
            for area in validated_areas
        ]
    )

    return service_request

MAX_REQUEST_IMAGES = 3


def validate_request_image_count(service_request, additional_images_count):
    if additional_images_count < 0:
        raise ValidationError("Additional image count cannot be negative.")

    existing_count = RequestImage.objects.filter(
        service_request=service_request,
    ).count()

    if existing_count + additional_images_count > MAX_REQUEST_IMAGES:
        raise ValidationError(
            f"A request cannot have more than {MAX_REQUEST_IMAGES} images."
        )



@transaction.atomic
def add_request_images(service_request, images):
    locked_request = ServiceRequest.objects.select_for_update().get(
        pk=service_request.pk,
    )

    validate_request_image_count(
        locked_request,
        len(images),
    )

    existing_count = RequestImage.objects.filter(
        service_request=locked_request,
    ).count()

    request_images = []

    for index, image in enumerate(images):
        request_image = RequestImage(
            service_request=locked_request,
            image=image,
            display_order=existing_count + index,
        )
        request_image.full_clean()
        request_images.append(request_image)

    for request_image in request_images:
        request_image.save()

    return request_images


@transaction.atomic
def delete_request_image(service_request, image_id):
    locked_request = ServiceRequest.objects.select_for_update().get(
        pk=service_request.pk,
    )

    if locked_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "Images can only be deleted while the request is active."
        )

    try:
        request_image = RequestImage.objects.get(
            pk=image_id,
            service_request=locked_request,
        )
    except RequestImage.DoesNotExist:
        raise ValidationError("The requested image does not exist.")

    image_name = request_image.image.name
    image_storage = request_image.image.storage

    request_image.delete()

    remaining_images = RequestImage.objects.filter(
        service_request=locked_request,
    ).order_by("display_order")

    for index, image in enumerate(remaining_images):
        if image.display_order != index:
            image.display_order = index
            image.save(update_fields=["display_order"])

    transaction.on_commit(
        lambda: image_storage.delete(image_name)
    )


@transaction.atomic
def replace_request_image(service_request, image_id, new_image):
    locked_request = ServiceRequest.objects.select_for_update().get(
        pk=service_request.pk,
    )

    if locked_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "Images can only be replaced while the request is active."
        )

    try:
        request_image = RequestImage.objects.get(
            pk=image_id,
            service_request=locked_request,
        )
    except RequestImage.DoesNotExist:
        raise ValidationError("The requested image does not exist.")

    old_image_name = request_image.image.name
    image_storage = request_image.image.storage

    request_image.image = new_image
    request_image.full_clean()

    try:
        request_image.save(update_fields=["image"])
    except Exception:
        new_image_name = request_image.image.name
        if new_image_name and new_image_name != old_image_name:
            image_storage.delete(new_image_name)
        raise

    transaction.on_commit(
        lambda: image_storage.delete(old_image_name)
    )

    return request_image


@transaction.atomic
def reorder_request_images(service_request, image_ids):
    locked_request = ServiceRequest.objects.select_for_update().get(
        pk=service_request.pk,
    )

    if locked_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "Images can only be reordered while the request is active."
        )

    if len(image_ids) != len(set(image_ids)):
        raise ValidationError("Duplicate image IDs are not allowed.")

    request_images = list(
        RequestImage.objects.select_for_update().filter(
            service_request=locked_request,
        ).order_by("display_order")
    )

    existing_ids = {image.id for image in request_images}

    if set(image_ids) != existing_ids:
        raise ValidationError(
            "The provided image IDs must match all images of the request."
        )

    images_by_id = {
        image.id: image for image in request_images
    }

    temporary_start = max(
        (image.display_order for image in request_images),
        default=-1,
    ) + len(request_images) + 1

    for index, image_id in enumerate(image_ids):
        image = images_by_id[image_id]
        image.display_order = temporary_start + index
        image.save(update_fields=["display_order"])

    for index, image_id in enumerate(image_ids):
        image = images_by_id[image_id]
        image.display_order = index
        image.save(update_fields=["display_order"])


def can_view_request_images(user, service_request):
    if not user or not user.is_authenticated:
        return False

    # Main administrator
    if user.is_superuser:
        return True

    # Request owner
    if service_request.customer_id == user.id:
        return True

    # Assigned specialist
    if service_request.assigned_specialist_id == user.id:
        return True

    # Specialist with explicit permission
    return service_request.specialist_permissions.filter(
        specialist_id=user.id,
    ).exists()

def get_request_image_file(user, image_id):
    try:
        request_image = RequestImage.objects.select_related(
            "service_request",
        ).get(pk=image_id)
    except RequestImage.DoesNotExist:
        raise ValidationError("The requested image does not exist.")

    if not can_view_request_images(
        user,
        request_image.service_request,
    ):
        raise ValidationError("You do not have permission to view this image.")

    return request_image.image


FINAL_AGREEMENT_TIMEOUT = timedelta(hours=24)
REQUEST_EXECUTION_PERIOD = timedelta(days=7)


def _change_request_status(service_request, new_status, changed_by, reason=""):
    old_status = service_request.status

    if old_status == new_status:
        return

    service_request.status = new_status
    service_request.save(update_fields=["status", "updated_at"])

    RequestStatusHistory.objects.create(
        service_request=service_request,
        from_status=old_status,
        to_status=new_status,
        changed_by=changed_by,
        reason=reason,
    )


def _restore_request_status(service_request, changed_by, reason=""):
    if (
        service_request.status
        != ServiceRequest.Status.PENDING_FINAL_AGREEMENT
    ):
        return

    has_active_conversations = Conversation.objects.filter(
        service_request=service_request,
        status=Conversation.Status.ACTIVE,
    ).exists()

    new_status = (
        ServiceRequest.Status.IN_CONVERSATION
        if has_active_conversations
        else ServiceRequest.Status.ACTIVE
    )

    _change_request_status(
        service_request,
        new_status,
        changed_by,
        reason,
    )

@transaction.atomic
def request_final_agreement(customer, service_request_id, specialist_id):
    if not customer or not customer.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not customer.is_active:
        raise ValidationError("Your account is inactive.")

    if not UserRole.objects.filter(
        user=customer,
        role=UserRole.Role.CUSTOMER,
    ).exists():
        raise ValidationError("Customer role is required.")

    try:
        service_request = ServiceRequest.objects.select_for_update().get(
            pk=service_request_id,
        )
    except ServiceRequest.DoesNotExist:
        raise ValidationError("Service request does not exist.")

    if service_request.customer_id != customer.id:
        raise ValidationError("You do not own this request.")

    if service_request.status != ServiceRequest.Status.IN_CONVERSATION:
        raise ValidationError("The request is not ready for final agreement.")

    if service_request.assigned_specialist_id is not None:
        raise ValidationError("A specialist has already been assigned.")

    try:
        specialist = UserRole.objects.select_related("user").get(
            user_id=specialist_id,
            role=UserRole.Role.SPECIALIST,
            user__is_active=True,
        ).user
    except UserRole.DoesNotExist:
        raise ValidationError("The selected specialist is unavailable.")

    has_selected_offer = Offer.objects.filter(
        service_request=service_request,
        specialist=specialist,
        status=Offer.Status.SELECTED,
    ).exists()

    if not has_selected_offer:
        raise ValidationError("The specialist does not have a selected offer.")

    has_active_conversation = Conversation.objects.filter(
        service_request=service_request,
        specialist=specialist,
        status=Conversation.Status.ACTIVE,
    ).exists()

    if not has_active_conversation:
        raise ValidationError("An active conversation is required.")

    existing_agreement = FinalAgreement.objects.filter(
        service_request=service_request,
        status=FinalAgreement.Status.PENDING,
    ).first()

    if existing_agreement:
        if existing_agreement.expires_at > timezone.now():
            raise ValidationError(
                "A pending final agreement already exists."
            )

        existing_agreement.status = FinalAgreement.Status.EXPIRED
        existing_agreement.responded_at = timezone.now()
        existing_agreement.save(
            update_fields=["status", "responded_at", "updated_at"],
        )

        _restore_request_status(
            service_request,
            customer,
            "Previous final agreement expired.",
        )

    now = timezone.now()

    agreement = FinalAgreement.objects.create(
        service_request=service_request,
        specialist=specialist,
        status=FinalAgreement.Status.PENDING,
        requested_at=now,
        expires_at=now + FINAL_AGREEMENT_TIMEOUT,
    )

    _change_request_status(
        service_request,
        ServiceRequest.Status.PENDING_FINAL_AGREEMENT,
        customer,
        "Final agreement requested.",
    )

    create_notification_safely(
        user=specialist,
        title="درخواست توافق نهایی",
        message="مشتری برای درخواست خدمات، توافق نهایی را ارسال کرده است.",
        event_type=Notification.EventType.FINAL_AGREEMENT_REQUESTED,
        related_object=agreement,
        deduplication_key=f"final_agreement_requested:{agreement.id}",
    )

    return agreement


@transaction.atomic
def respond_to_final_agreement(
    specialist,
    agreement_id,
    confirmed,
    reason="",
):
    if not specialist or not specialist.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not specialist.is_active:
        raise ValidationError("Your account is inactive.")

    if not UserRole.objects.filter(
        user=specialist,
        role=UserRole.Role.SPECIALIST,
    ).exists():
        raise ValidationError("Specialist role is required.")

    if not isinstance(confirmed, bool):
        raise ValidationError("Invalid agreement response.")

    if reason is None:
        reason = ""

    if not isinstance(reason, str):
        raise ValidationError("Invalid response reason.")

    reason = reason.strip()

    try:
        agreement_reference = FinalAgreement.objects.only(
            "service_request_id",
        ).get(pk=agreement_id)
    except FinalAgreement.DoesNotExist:
        raise ValidationError("Final agreement does not exist.")

    service_request = ServiceRequest.objects.select_for_update().get(
        pk=agreement_reference.service_request_id,
    )

    try:
        agreement = FinalAgreement.objects.select_for_update().get(
            pk=agreement_id,
            service_request=service_request,
        )
    except FinalAgreement.DoesNotExist:
        raise ValidationError("Final agreement does not exist.")

    if agreement.specialist_id != specialist.id:
        raise ValidationError("You cannot respond to this agreement.")

    if agreement.status != FinalAgreement.Status.PENDING:
        raise ValidationError("This agreement is no longer pending.")

    if service_request.status != ServiceRequest.Status.PENDING_FINAL_AGREEMENT:
        raise ValidationError("The request is not awaiting final agreement.")

    now = timezone.now()

    if now >= agreement.expires_at:
        agreement.status = FinalAgreement.Status.EXPIRED
        agreement.responded_at = now
        agreement.save(
            update_fields=["status", "responded_at", "updated_at"],
        )

        _restore_request_status(
            service_request,
            specialist,
            "Final agreement expired.",
        )

        create_notification_safely(
            user=service_request.customer,
            title="توافق نهایی منقضی شد",
            message=(
                "مهلت پاسخ‌گویی به توافق نهایی به پایان رسید "
                "و وضعیت درخواست به حالت قبلی بازگشت."
            ),
            event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
            related_object=agreement,
            deduplication_key=f"final_agreement_expired:{agreement.id}",
        )

        return agreement

    if confirmed:
        agreement.status = FinalAgreement.Status.CONFIRMED
        service_request.assigned_specialist = specialist
        service_request.execution_deadline = (
            now + REQUEST_EXECUTION_PERIOD
        )

        service_request.save(
            update_fields=[
                "assigned_specialist",
                "execution_deadline",
                "updated_at",
            ]
        )

        _change_request_status(
            service_request,
            ServiceRequest.Status.IN_PROGRESS,
            specialist,
            "Final agreement confirmed.",
        )

    else:
        agreement.status = FinalAgreement.Status.REJECTED
        agreement.response_reason = reason

        _restore_request_status(
            service_request,
            specialist,
            reason or "Final agreement rejected.",
        )

    agreement.responded_at = now
    agreement.save(
        update_fields=[
            "status",
            "responded_at",
            "response_reason",
            "updated_at",
        ]
    )

    if agreement.status == FinalAgreement.Status.CONFIRMED:
        create_notification_safely(
            user=service_request.customer,
            title="توافق نهایی تأیید شد",
            message="متخصص توافق نهایی را تأیید کرد و اجرای درخواست آغاز شد.",
            event_type=Notification.EventType.FINAL_AGREEMENT_CONFIRMED,
            related_object=agreement,
            deduplication_key=f"final_agreement_confirmed:{agreement.id}",
        )

    elif agreement.status == FinalAgreement.Status.REJECTED:
        create_notification_safely(
            user=service_request.customer,
            title="توافق نهایی رد شد",
            message=(
                agreement.response_reason
                or "متخصص درخواست توافق نهایی را نپذیرفت."
            ),
            event_type=Notification.EventType.FINAL_AGREEMENT_REJECTED,
            related_object=agreement,
            deduplication_key=f"final_agreement_rejected:{agreement.id}",
        )
    return agreement


@transaction.atomic
def expire_final_agreements():
    now = timezone.now()

    expired_count = 0

    pending_ids = list(
        FinalAgreement.objects.filter(
            status=FinalAgreement.Status.PENDING,
            expires_at__lte=now,
        ).values_list("id", flat=True)
    )

    for agreement_id in pending_ids:
        reference = FinalAgreement.objects.filter(
            pk=agreement_id,
        ).values("service_request_id").first()

        if not reference:
            continue

        service_request = ServiceRequest.objects.select_for_update().get(
            pk=reference["service_request_id"],
        )

        try:
            agreement = FinalAgreement.objects.select_for_update().get(
                pk=agreement_id,
                status=FinalAgreement.Status.PENDING,
                expires_at__lte=now,
            )
        except FinalAgreement.DoesNotExist:
            continue

        agreement.status = FinalAgreement.Status.EXPIRED
        agreement.responded_at = now
        agreement.save(
            update_fields=["status", "responded_at", "updated_at"],
        )

        _restore_request_status(
            service_request,
            None,
            "Final agreement expired.",
        )
        create_notification_safely(
            user=service_request.customer,
            title="توافق نهایی منقضی شد",
            message=(
                "مهلت پاسخ‌گویی به توافق نهایی به پایان رسید "
                "و وضعیت درخواست به حالت قبلی بازگشت."
            ),
            event_type=Notification.EventType.FINAL_AGREEMENT_EXPIRED,
            related_object=agreement,
            deduplication_key=f"final_agreement_expired:{agreement.id}",
        )
        expired_count += 1

    return expired_count


def _validate_request_owner(service_request, customer):
    if not customer.is_authenticated or not customer.is_active:
        raise ValidationError("حساب کاربری معتبر نیست.")

    if not customer.roles.filter(role=UserRole.Role.CUSTOMER).exists():
        raise ValidationError("فقط مشتری می‌تواند این عملیات را انجام دهد.")

    if service_request.customer_id != customer.id:
        raise ValidationError("شما مالک این درخواست نیستید.")


def _close_request_open_conversations(service_request, customer, reason):
    from apps.conversations.services import close_conversation

    now = timezone.now()

    active_conversations = Conversation.objects.filter(
        service_request=service_request,
        status=Conversation.Status.ACTIVE,
    )

    for conversation_id in active_conversations.values_list("id", flat=True):
        close_conversation(
            conversation_id=conversation_id,
            closed_by=customer,
            reason=reason,
        )

    Conversation.objects.filter(
        service_request=service_request,
        status=Conversation.Status.PENDING,
    ).update(
        status=Conversation.Status.CLOSED,
        closed_at=now,
        closed_by=customer,
        close_reason=reason,
        updated_at=now,
    )


def _deactivate_request_active_offers(service_request):
    now = timezone.now()

    Offer.objects.filter(
        service_request=service_request,
        status=Offer.Status.ACTIVE,
    ).update(
        status=Offer.Status.INACTIVE,
        updated_at=now,
    )


@transaction.atomic
def complete_service_request(customer, service_request_id):
    service_request = ServiceRequest.objects.select_for_update().get(
        pk=service_request_id,
    )

    _validate_request_owner(service_request, customer)

    if service_request.status != ServiceRequest.Status.IN_PROGRESS:
        raise ValidationError(
            "فقط درخواست در حال انجام را می‌توان تکمیل کرد."
        )

    reason = "درخواست توسط مشتری تکمیل شد."

    _close_request_open_conversations(
        service_request,
        customer,
        reason,
    )

    _deactivate_request_active_offers(service_request)

    _change_request_status(
        service_request,
        ServiceRequest.Status.COMPLETED,
        customer,
        reason=reason,
    )

    if service_request.assigned_specialist_id:
        create_notification_safely(
            user=service_request.assigned_specialist,
            title="درخواست تکمیل شد",
            message="مشتری تکمیل خدمات را تأیید کرد.",
            event_type=Notification.EventType.REQUEST_COMPLETED,
            related_object=service_request,
            deduplication_key=f"request_completed:{service_request.id}",
        )

    return service_request


@transaction.atomic
def cancel_service_request(customer, service_request_id, reason=""):
    service_request = ServiceRequest.objects.select_for_update().get(
        pk=service_request_id,
    )

    _validate_request_owner(service_request, customer)

    cancellable_statuses = {
        ServiceRequest.Status.ACTIVE,
        ServiceRequest.Status.IN_CONVERSATION,
        ServiceRequest.Status.PENDING_FINAL_AGREEMENT,
        ServiceRequest.Status.IN_PROGRESS,
    }

    if service_request.status not in cancellable_statuses:
        raise ValidationError(
            "این درخواست در وضعیت فعلی قابل لغو نیست."
        )

    cancellation_reason = reason.strip() or "درخواست توسط مشتری لغو شد."
    now = timezone.now()

    specialists_to_notify = {}

    if service_request.assigned_specialist_id:
        specialists_to_notify[
            service_request.assigned_specialist_id
        ] = service_request.assigned_specialist

    active_conversations = Conversation.objects.filter(
        service_request=service_request,
        status__in=[
            Conversation.Status.PENDING,
            Conversation.Status.ACTIVE,
        ],
    ).select_related("specialist")

    for conversation in active_conversations:
        specialists_to_notify[
            conversation.specialist_id
        ] = conversation.specialist

    pending_agreements = FinalAgreement.objects.filter(
        service_request=service_request,
        status=FinalAgreement.Status.PENDING,
    ).select_related("specialist")

    for agreement in pending_agreements:
        specialists_to_notify[
            agreement.specialist_id
        ] = agreement.specialist

    _close_request_open_conversations(
        service_request,
        customer,
        cancellation_reason,
    )

    _deactivate_request_active_offers(service_request)

    FinalAgreement.objects.filter(
        service_request=service_request,
        status=FinalAgreement.Status.PENDING,
    ).update(
        status=FinalAgreement.Status.EXPIRED,
        responded_at=now,
        response_reason=cancellation_reason,
        updated_at=now,
    )

    _change_request_status(
        service_request,
        ServiceRequest.Status.CANCELLED,
        customer,
        reason=cancellation_reason,
    )

    RequestResolutionHistory.objects.create(
        service_request=service_request,
        action=RequestResolutionHistory.Action.CANCELLED,
        performed_by=customer,
        reason=cancellation_reason,
    )

    for specialist in specialists_to_notify.values():
        create_notification_safely(
            user=specialist,
            title="درخواست لغو شد",
            message=(
                f"مشتری درخواست خدمات را لغو کرد: "
                f"{cancellation_reason}"
            ),
            event_type=Notification.EventType.REQUEST_CANCELLED,
            related_object=service_request,
            deduplication_key=(
                f"request_cancelled:{service_request.id}:"
                f"{specialist.id}"
            ),
        )

    return service_request

@transaction.atomic
def grant_specialist_permission(
    customer,
    service_request_id,
    specialist_id,
):
    if not customer or not customer.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not customer.is_active:
        raise ValidationError("Your account is inactive.")

    if not UserRole.objects.filter(
        user=customer,
        role=UserRole.Role.CUSTOMER,
    ).exists():
        raise ValidationError("Customer role is required.")

    try:
        service_request = ServiceRequest.objects.select_for_update().get(
            pk=service_request_id,
        )
    except ServiceRequest.DoesNotExist:
        raise ValidationError("Service request does not exist.")

    if service_request.customer_id != customer.id:
        raise ValidationError("You do not own this request.")

    if service_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "Permission can only be granted for active requests."
        )

    from django.contrib.auth import get_user_model

    User = get_user_model()

    try:
        specialist = User.objects.get(pk=specialist_id)
    except User.DoesNotExist:
        raise ValidationError("Specialist does not exist.")

    if not specialist.is_active:
        raise ValidationError("Specialist account is inactive.")

    if not UserRole.objects.filter(
        user=specialist,
        role=UserRole.Role.SPECIALIST,
    ).exists():
        raise ValidationError("Specialist role is required.")

    has_previous_interaction = (
        Offer.objects.filter(
            service_request=service_request,
            specialist=specialist,
        ).exists()
        or Conversation.objects.filter(
            service_request=service_request,
            specialist=specialist,
        ).exists()
    )

    if not has_previous_interaction:
        raise ValidationError(
            "The specialist has no previous interaction with this request."
        )

    permission, created = RequestSpecialistPermission.objects.get_or_create(
        service_request=service_request,
        specialist=specialist,
        defaults={
            "granted_by": customer,
        },
    )

    return permission, created

