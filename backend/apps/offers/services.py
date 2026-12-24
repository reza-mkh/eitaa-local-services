from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import UserRole
from apps.conversations.models import Conversation
from apps.offers.models import Offer
from apps.profiles.services import find_matching_specialists
from apps.requests.models import (
    RequestSpecialistPermission,
    ServiceRequest,
)
from apps.conversations.services import request_conversation
from apps.notifications.services import create_notification_safely
from apps.notifications.models import Notification

def _validate_offer_data(amount, description):
    if amount is not None:
        try:
            amount = Decimal(str(amount))
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError("Invalid offer amount.")

        if not amount.is_finite() or amount < 0:
            raise ValidationError("Offer amount must be non-negative.")

    if description is None:
        description = ""

    if not isinstance(description, str):
        raise ValidationError("Offer description must be text.")

    description = description.strip()

    if len(description) > 500:
        raise ValidationError(
            "Offer description cannot exceed 500 characters."
        )

    return amount, description


def _has_previous_interaction(service_request, specialist):
    return (
        Offer.objects.filter(
            service_request=service_request,
            specialist=specialist,
        ).exists()
        or Conversation.objects.filter(
            service_request=service_request,
            specialist=specialist,
        ).exists()
    )


def _has_customer_permission(service_request, specialist):
    return RequestSpecialistPermission.objects.filter(
        service_request=service_request,
        specialist=specialist,
        granted_by=service_request.customer,
    ).exists()


@transaction.atomic
def create_offer(
    specialist,
    service_request_id,
    amount=None,
    description="",
):
    try:
        service_request = ServiceRequest.objects.select_for_update().get(
            pk=service_request_id,
        )
    except ServiceRequest.DoesNotExist:
        raise ValidationError("Service request does not exist.")

    if service_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "Offers can only be submitted for active requests."
        )
    if not specialist or not specialist.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not specialist.is_active:
        raise ValidationError("Your account is inactive.")

    if not UserRole.objects.filter(
        user=specialist,
        role=UserRole.Role.SPECIALIST,
    ).exists():
        raise ValidationError("Specialist role is required.")

    amount, description = _validate_offer_data(
        amount,
        description,
    )
    if Offer.objects.filter(
        service_request=service_request,
        specialist=specialist,
        status=Offer.Status.ACTIVE,
    ).exists():
        raise ValidationError(
            "You already have an active offer for this request."
        )

    matching_specialists = find_matching_specialists(service_request)

    if not any(
        profile.user_id == specialist.id
        for profile in matching_specialists
    ):
        raise ValidationError(
            "You are not eligible to submit an offer for this request."
        )

    if _has_previous_interaction(service_request, specialist):
        if not _has_customer_permission(service_request, specialist):
            raise ValidationError(
                "Customer permission is required to submit a new offer."
            )

    offer = Offer(
        service_request=service_request,
        specialist=specialist,
        amount=amount,
        description=description,
        status=Offer.Status.ACTIVE,
    )

    offer.full_clean()

    try:
        with transaction.atomic():
            offer.save()
    except IntegrityError:
        raise ValidationError(
            "You already have an active offer for this request."
        )

    create_notification_safely(
        user=service_request.customer,
        title="پیشنهاد جدید دریافت شد",
        message="یک متخصص برای درخواست شما پیشنهاد ثبت کرده است.",
        event_type=Notification.EventType.NEW_OFFER,
        related_object=service_request,
        deduplication_key=f"new_offer:{offer.id}",
    )

    return offer


@transaction.atomic
def update_offer(
    offer_id,
    specialist,
    amount=None,
    description="",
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

    try:
        offer = Offer.objects.select_for_update().select_related(
            "service_request",
        ).get(pk=offer_id)
    except Offer.DoesNotExist:
        raise ValidationError("Offer does not exist.")

    if offer.specialist_id != specialist.id:
        raise ValidationError("You cannot edit another specialist's offer.")

    if offer.status != Offer.Status.ACTIVE:
        raise ValidationError("Only active offers can be edited.")

    if offer.service_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError("This request is not accepting offer changes.")

    amount, description = _validate_offer_data(
        amount,
        description,
    )

    offer.amount = amount
    offer.description = description
    offer.full_clean()
    offer.save(update_fields=["amount", "description", "updated_at"])

    return offer


@transaction.atomic
def withdraw_offer(offer_id, specialist):
    if not specialist or not specialist.is_authenticated:
        raise ValidationError("Authentication is required.")
    if not specialist.is_active:
        raise ValidationError("Your account is inactive.")

    if not UserRole.objects.filter(
        user=specialist,
        role=UserRole.Role.SPECIALIST,
    ).exists():
        raise ValidationError("Specialist role is required.")

    try:
        offer = Offer.objects.select_for_update().select_related(
            "service_request",
        ).get(pk=offer_id)
    except Offer.DoesNotExist:
        raise ValidationError("Offer does not exist.")

    if offer.specialist_id != specialist.id:
        raise ValidationError(
            "You cannot withdraw another specialist's offer."
        )

    if offer.status != Offer.Status.ACTIVE:
        raise ValidationError("Only active offers can be withdrawn.")

    if offer.service_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "This request does not allow offer withdrawal."
        )

    offer.status = Offer.Status.WITHDRAWN
    offer.save(update_fields=["status", "updated_at"])

    return offer


@transaction.atomic
def deactivate_active_offers(service_request_id):
    try:
        service_request = ServiceRequest.objects.select_for_update().get(
            pk=service_request_id,
        )
    except ServiceRequest.DoesNotExist:
        raise ValidationError("Service request does not exist.")

    return Offer.objects.filter(
        service_request=service_request,
        status=Offer.Status.ACTIVE,
    ).update(
        status=Offer.Status.INACTIVE,
        updated_at=timezone.now(),
    )

@transaction.atomic
def select_offer_and_request_conversation(offer_id, customer):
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
        offer_reference = Offer.objects.only(
            "service_request_id",
        ).get(pk=offer_id)
    except Offer.DoesNotExist:
        raise ValidationError("Offer does not exist.")

    try:
        service_request = ServiceRequest.objects.select_for_update().get(
            pk=offer_reference.service_request_id,
        )
    except ServiceRequest.DoesNotExist:
        raise ValidationError("Service request does not exist.")

    if service_request.customer_id != customer.id:
        raise ValidationError("You do not own this request.")

    if service_request.status != ServiceRequest.Status.ACTIVE:
        raise ValidationError(
            "This request is not accepting offer selection."
        )

    try:
        offer = Offer.objects.select_for_update().select_related(
            "specialist",
        ).get(
            pk=offer_id,
            service_request=service_request,
        )
    except Offer.DoesNotExist:
        raise ValidationError("Offer does not exist.")

    if offer.status != Offer.Status.ACTIVE:
        raise ValidationError("Only active offers can be selected.")

    offer.status = Offer.Status.SELECTED
    offer.save(update_fields=["status", "updated_at"])

    Offer.objects.filter(
        service_request=service_request,
        status=Offer.Status.ACTIVE,
    ).exclude(
        pk=offer.pk,
    ).update(
        status=Offer.Status.INACTIVE,
        updated_at=timezone.now(),
    )

    conversation = request_conversation(
        requested_by=customer,
        service_request_id=service_request.id,
        specialist_id=offer.specialist_id,
    )

    return offer, conversation