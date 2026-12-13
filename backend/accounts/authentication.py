from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from .models import LegacyUser


class LegacyUserJWTAuthentication(JWTAuthentication):
    """Resolves JWT user IDs against the pre-existing PostgreSQL users table."""

    def get_user(self, validated_token):
        user_id = validated_token.get("user_id")
        if user_id is None:
            raise AuthenticationFailed("Token has no user identifier.")
        try:
            return LegacyUser.objects.get(pk=user_id)
        except LegacyUser.DoesNotExist as error:
            raise AuthenticationFailed("User no longer exists.") from error
