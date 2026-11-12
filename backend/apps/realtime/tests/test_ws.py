import pytest
from asgiref.sync import async_to_sync
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator

from apps.accounts.tests.factories import AgentFactory, UserFactory
from apps.accounts.tokens import issue_tokens
from apps.realtime.consumers import CLOSE_FORBIDDEN, CLOSE_UNAUTHORIZED
from apps.realtime.publish import _send
from apps.realtime.routing import websocket_urlpatterns
from apps.shops.tests.factories import ShopFactory

pytestmark = pytest.mark.django_db(transaction=True)

app = URLRouter(websocket_urlpatterns)


async def _open(token):
    socket = WebsocketCommunicator(app, "/ws/shop/")
    connected, _ = await socket.connect()
    assert connected
    await socket.send_json_to({"type": "auth", "token": token})
    return socket


def test_admin_receives_only_own_shop_events():
    shop, other = ShopFactory(), ShopFactory()
    admin = UserFactory(shop=shop)
    access, _ = issue_tokens(admin)

    async def scenario():
        socket = await _open(access)
        assert await socket.receive_json_from() == {"type": "ready"}
        await socket.send_json_to({"type": "ping"})
        assert await socket.receive_json_from() == {"type": "pong"}
        from channels.db import database_sync_to_async

        await database_sync_to_async(_send)(other.id, {"type": "order.new", "order": {"number": 99}})
        await database_sync_to_async(_send)(shop.id, {"type": "order.new", "order": {"number": 1}})
        assert await socket.receive_json_from() == {"type": "order.new", "order": {"number": 1}}
        assert await socket.receive_nothing(timeout=0.2)
        await socket.disconnect()

    async_to_sync(scenario)()


@pytest.mark.parametrize("case", ["garbage", "agent", "revoked", "first_message_not_auth"])
def test_refused_sockets_are_closed(case):
    shop = ShopFactory()
    admin = UserFactory(shop=shop)
    token = issue_tokens(admin)[0]
    expected = CLOSE_UNAUTHORIZED
    if case == "garbage":
        token = "not-a-jwt"
    elif case == "agent":
        token = issue_tokens(AgentFactory(shop=shop))[0]
        expected = CLOSE_FORBIDDEN
    elif case == "revoked":
        admin.bump_token_version()

    async def scenario():
        socket = WebsocketCommunicator(app, "/ws/shop/")
        await socket.connect()
        if case == "first_message_not_auth":
            await socket.send_json_to({"type": "ping"})
        else:
            await socket.send_json_to({"type": "auth", "token": token})
        output = await socket.receive_output()
        assert output == {"type": "websocket.close", "code": expected}
        await socket.disconnect()

    async_to_sync(scenario)()


def test_order_creation_publishes_after_commit():
    """End-to-end: a committed order reaches the shop's dashboard socket."""
    import uuid
    from decimal import Decimal as D

    from rest_framework.test import APIClient

    from apps.catalog.tests.factories import ProductFactory
    from apps.customers.tests.factories import CustomerFactory
    from apps.inventory.models import MovementKind
    from apps.inventory.services import StockChange, apply_stock_changes

    shop = ShopFactory()
    admin = UserFactory(shop=shop)
    agent = AgentFactory(shop=shop)
    customer = CustomerFactory(shop=shop, name="Baraka")
    product = ProductFactory(shop=shop)
    apply_stock_changes(shop.id, [StockChange(product.id, D("5"), MovementKind.IN)])
    access = issue_tokens(admin)[0]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(agent)[0]}")

    async def scenario():
        from channels.db import database_sync_to_async

        socket = await _open(access)
        await socket.receive_json_from()
        response = await database_sync_to_async(client.post)(
            "/api/v1/orders/",
            {"customer_id": str(customer.id), "items": [{"product_id": str(product.id), "quantity": "1"}]},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        assert response.status_code == 201
        event = await socket.receive_json_from(timeout=2)
        assert event["type"] == "order.new"
        assert event["order"]["number"] == 1 and event["order"]["customer_name"] == "Baraka"
        assert event["order"]["source"] == "agent"
        await socket.disconnect()

    async_to_sync(scenario)()
