from apps.accounts.models import User
from apps.accounts.services.eitaa_auth import validate_init_data
from apps.accounts.services.user_sync import sync_eitaa_user


def authenticate_eitaa_user(
    init_data: str,
    bot_token: str,
) -> User:
    validated_data = validate_init_data(
        init_data=init_data,
        bot_token=bot_token,
    )

    user_data = validated_data["user"]

    return sync_eitaa_user(user_data)