from apps.accounts.models import User


def sync_eitaa_user(user_data: dict) -> User:
    eitaa_user_id = str(user_data["id"])

    defaults = {
        "eitaa_username": user_data.get("username") or None,
        "first_name": user_data.get("first_name", ""),
        "last_name": user_data.get("last_name", ""),
    }

    user, created = User.objects.update_or_create(
        eitaa_user_id=eitaa_user_id,
        defaults=defaults,
    )

    return user
