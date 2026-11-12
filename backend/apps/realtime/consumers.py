"""Shop dashboard WebSocket.

Protocol: the client connects to /ws/shop/ and sends `{"type": "auth", "token": "<access JWT>"}` as its
FIRST message (the token never goes in the URL, so it is not written to proxy logs). Only an active
SHOP_ADMIN of an active shop is subscribed; anyone else is closed with 4401/4403. Unauthenticated
sockets are closed after AUTH_TIMEOUT seconds.
"""

import asyncio

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .publish import shop_group

AUTH_TIMEOUT = 10
CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN = 4403


@database_sync_to_async
def _user_for(token: str):
    """Same checks as the REST auth: signature, expiry, active user, token_version; then role and shop."""
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    from apps.accounts.models import User
    from apps.core.authentication import TOKEN_VERSION_CLAIM
    from apps.core.roles import Role

    try:
        access = AccessToken(token)
    except TokenError:
        return None, CLOSE_UNAUTHORIZED
    user = User.objects.select_related("shop").filter(pk=access.get("user_id")).first()
    if user is None or not user.is_active or access.get(TOKEN_VERSION_CLAIM) != user.token_version:
        return None, CLOSE_UNAUTHORIZED
    if user.role != Role.SHOP_ADMIN or user.shop is None or not user.shop.is_active:
        return None, CLOSE_FORBIDDEN
    return user, None


class ShopConsumer(AsyncJsonWebsocketConsumer):
    group: str | None = None
    _timeout: asyncio.Task | None = None

    async def connect(self):
        await self.accept()
        self._timeout = asyncio.create_task(self._close_if_silent())

    async def _close_if_silent(self):
        await asyncio.sleep(AUTH_TIMEOUT)
        if self.group is None:
            await self.close(code=CLOSE_UNAUTHORIZED)

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            return
        kind = content.get("type")
        if self.group is None:
            if kind != "auth" or not isinstance(content.get("token"), str):
                await self.close(code=CLOSE_UNAUTHORIZED)
                return
            user, error = await _user_for(content["token"])
            if user is None:
                await self.close(code=error)
                return
            self.group = shop_group(user.shop_id)
            await self.channel_layer.group_add(self.group, self.channel_name)
            if self._timeout:
                self._timeout.cancel()
            await self.send_json({"type": "ready"})
        elif kind == "ping":
            await self.send_json({"type": "pong"})

    async def disconnect(self, code):
        if self._timeout:
            self._timeout.cancel()
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def order_new(self, event):
        await self.send_json({"type": "order.new", "order": event["order"]})
