
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User, UserRole
from apps.conversations.models import Conversation
from apps.notifications.models import Notification
from apps.notifications.services import create_notification_safely
from apps.offers.models import Offer
from apps.requests.models import (
    RequestStatusHistory,
    ServiceRequest,
)


def _get_authenticated_user(user):
    if not user or not user.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not user.is_active:
        raise ValidationError("Your account is inactive.")

    return user


def _get_conversation(conversation_id, lock=False):
    queryset = Conversation.objects.select_related(
        "service_request",
        "service_request__customer",
        "specialist",
        "requested_by",
    )

    if lock:
        queryset = queryset.select_for_update(of=("self",))

    try:
        return queryset.get(pk=conversation_id)
    except Conversation.DoesNotExist:
        raise ValidationError("Conversation does not exist.")


def _get_locked_conversation(conversation_id):
    # First read the conversation to determine its request.
    conversation = _get_conversation(conversation_id)

    # All conversation operations lock the request before the conversation.
    ServiceRequest.objects.select_for_update().get(
        pk=conversation.service_request_id,
    )

    return _get_conversation(conversation_id, lock=True)


def _validate_participant(user, service_request, specialist):
    is_customer = (
        user.id == service_request.customer_id
        and UserRole.objects.filter(
            user=user,
            role=UserRole.Role.CUSTOMER,
        ).exists()
    )

    is_specialist = (
        user.id == specialist.id
        and UserRole.objects.filter(
            user=user,
            role=UserRole.Role.SPECIALIST,
        ).exists()
    )

    if not is_customer and not is_specialist:
        raise ValidationError(
            "You are not a participant in this conversation."
        )


def _validate_specialist_offer(service_request, specialist):
    has_offer = Offer.objects.filter(
        service_request=service_request,
        specialist=specialist,
        status__in=[
            Offer.Status.ACTIVE,
            Offer.Status.SELECTED,
        ],
    ).exists()

    if not has_offer:
        raise ValidationError(
            "The specialist must have an eligible offer for this request."
        )


def _notify_conversation_participant(
    recipient,
    conversation,
    event_type,
    title,
    message,
):
    create_notification_safely(
        user=recipient,
        title=title,
        message=message,
        event_type=event_type,
        is_essential=True,
        related_object=conversation,
        deduplication_key=(
            f"conversation:{conversation.pk}:{event_type}"
        ),
    )

def _get_other_participant(conversation, user):
    if user.pk == conversation.service_request.customer_id:
        return conversation.specialist

    return conversation.service_request.customer

def _change_request_status(
    service_request,
    new_status,
    changed_by,
    reason="",
):
    old_status = service_request.status

    if old_status == new_status:
        return

    service_request.status = new_status
    service_request.save(
        update_fields=["status", "updated_at"],
    )

    RequestStatusHistory.objects.create(
        service_request=service_request,
        from_status=old_status,
        to_status=new_status,
        changed_by=changed_by,
        reason=reason,
    )


@transaction.atomic
def request_conversation(
    requested_by,
    service_request_id,
    specialist_id,
):
    requested_by = _get_authenticated_user(requested_by)

    try:
        service_request = ServiceRequest.objects.select_for_update().get(
            pk=service_request_id,
        )
    except ServiceRequest.DoesNotExist:
        raise ValidationError("Service request does not exist.")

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

    _validate_participant(
        requested_by,
        service_request,
        specialist,
    )

    if service_request.status not in (
        ServiceRequest.Status.ACTIVE,
        ServiceRequest.Status.IN_CONVERSATION,
    ):
        raise ValidationError(
            "Conversation requests are not allowed for this request status."
        )

    _validate_specialist_offer(service_request, specialist)

    conversation = Conversation(
        service_request=service_request,
        specialist=specialist,
        requested_by=requested_by,
        status=Conversation.Status.PENDING,
    )

    conversation.full_clean()

    try:
        with transaction.atomic():
            conversation.save()
    except IntegrityError:
        raise ValidationError(
            "An open or pending conversation already exists."
        )

    recipient = _get_other_participant(conversation, requested_by)

    _notify_conversation_participant(
        recipient=recipient,
        conversation=conversation,
        event_type=Notification.EventType.CONVERSATION_REQUESTED,
        title="درخواست گفت‌وگوی جدید",
        message="برای شما درخواست گفت‌وگوی جدیدی ثبت شده است.",
    )

    return conversation


@transaction.atomic
def approve_conversation(conversation_id, responder):
    responder = _get_authenticated_user(responder)

    conversation = _get_locked_conversation(conversation_id)

    service_request = conversation.service_request

    if conversation.status != Conversation.Status.PENDING:
        raise ValidationError(
            "Only pending conversations can be approved."
        )

    if responder.id == conversation.requested_by_id:
        raise ValidationError(
            "The requester cannot approve their own conversation request."
        )

    _validate_participant(
        responder,
        service_request,
        conversation.specialist,
    )

    if service_request.status not in (
        ServiceRequest.Status.ACTIVE,
        ServiceRequest.Status.IN_CONVERSATION,
    ):
        raise ValidationError(
            "This request no longer allows conversations."
        )

    conversation.status = Conversation.Status.ACTIVE
    conversation.responded_at = timezone.now()
    conversation.save(
        update_fields=[
            "status",
            "responded_at",
            "updated_at",
        ],
    )

    if service_request.status == ServiceRequest.Status.ACTIVE:
        _change_request_status(
            service_request,
            ServiceRequest.Status.IN_CONVERSATION,
            responder,
            reason="Initial conversation approved.",
        )

    _notify_conversation_participant(
        recipient=conversation.requested_by,
        conversation=conversation,
        event_type=Notification.EventType.CONVERSATION_APPROVED,
        title="درخواست گفت‌وگو تأیید شد",
        message="درخواست گفت‌وگوی شما تأیید شده است.",
    )

    return conversation


@transaction.atomic
def reject_conversation(
    conversation_id,
    responder,
    reason="",
):
    responder = _get_authenticated_user(responder)

    if not isinstance(reason, str):
        raise ValidationError("Rejection reason must be text.")

    conversation = _get_locked_conversation(conversation_id)

    service_request = conversation.service_request

    if conversation.status != Conversation.Status.PENDING:
        raise ValidationError(
            "Only pending conversations can be rejected."
        )

    if responder.id == conversation.requested_by_id:
        raise ValidationError(
            "The requester cannot reject their own conversation request."
        )

    _validate_participant(
        responder,
        service_request,
        conversation.specialist,
    )

    conversation.status = Conversation.Status.REJECTED
    conversation.responded_at = timezone.now()
    conversation.response_reason = reason.strip()
    conversation.save(
        update_fields=[
            "status",
            "responded_at",
            "response_reason",
            "updated_at",
        ],
    )

    _notify_conversation_participant(
        recipient=conversation.requested_by,
        conversation=conversation,
        event_type=Notification.EventType.CONVERSATION_REJECTED,
        title="درخواست گفت‌وگو رد شد",
        message=(
            "درخواست گفت‌وگوی شما رد شده است."
            if not conversation.response_reason
            else (
                "درخواست گفت‌وگوی شما رد شده است. "
                f"دلیل: {conversation.response_reason}"
            )
        ),
    )

    return conversation


@transaction.atomic
def close_conversation(
    conversation_id,
    closed_by,
    reason="",
):
    closed_by = _get_authenticated_user(closed_by)

    if not isinstance(reason, str):
        raise ValidationError("Close reason must be text.")

    conversation = _get_locked_conversation(conversation_id)

    service_request = conversation.service_request

    if conversation.status != Conversation.Status.ACTIVE:
        raise ValidationError(
            "Only active conversations can be closed."
        )

    _validate_participant(
        closed_by,
        service_request,
        conversation.specialist,
    )

    conversation.status = Conversation.Status.CLOSED
    conversation.closed_at = timezone.now()
    conversation.closed_by = closed_by
    conversation.close_reason = reason.strip()
    conversation.save(
        update_fields=[
            "status",
            "closed_at",
            "closed_by",
            "close_reason",
            "updated_at",
        ],
    )

    has_other_active_conversation = Conversation.objects.filter(
        service_request=service_request,
        status=Conversation.Status.ACTIVE,
    ).exclude(pk=conversation.pk).exists()

    if (
        not has_other_active_conversation
        and service_request.status == ServiceRequest.Status.IN_CONVERSATION
    ):
        _change_request_status(
            service_request,
            ServiceRequest.Status.ACTIVE,
            closed_by,
            reason="All initial conversations have been closed.",
        )

    recipient = _get_other_participant(conversation, closed_by)

    _notify_conversation_participant(
        recipient=recipient,
        conversation=conversation,
        event_type=Notification.EventType.CONVERSATION_CLOSED,
        title="گفت‌وگو خاتمه یافت",
        message=(
            "گفت‌وگوی اولیه این درخواست توسط طرف مقابل خاتمه یافت."
            if not conversation.close_reason
            else (
                "گفت‌وگوی اولیه این درخواست توسط طرف مقابل خاتمه یافت. "
                f"دلیل: {conversation.close_reason}"
            )
        ),
    )

    return conversation
