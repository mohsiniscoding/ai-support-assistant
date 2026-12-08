from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed


def is_expired(token: Token) -> bool:
    return token.created < timezone.now() - timedelta(days=settings.TOKEN_TTL_DAYS)


def token_for(user) -> Token:
    """The user's token, replaced by a new one if it has expired."""
    token, _ = Token.objects.get_or_create(user=user)
    if is_expired(token):
        token.delete()
        token = Token.objects.create(user=user)
    return token


class ExpiringTokenAuthentication(TokenAuthentication):
    """DRF tokens never expire on their own; these stop working
    TOKEN_TTL_DAYS after login, and the expired token is deleted."""

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if is_expired(token):
            token.delete()
            raise AuthenticationFailed("Your session expired. Log in again.")
        return user, token
