from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .live import order_group, participating_orders


class OrderConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.order_id = self.scope["url_route"]["kwargs"]["order_id"]
        self.room = order_group(self.order_id)
        user = self.scope["user"]
        if not user.is_authenticated or not await self.is_participant(user):
            await self.close(code=4404)
            return
        await self.channel_layer.group_add(self.room, self.channel_name)
        await self.accept()
        await self.send_json({"type": "ready", "order": self.order_id})

    async def disconnect(self, code):
        if hasattr(self, "room"):
            await self.channel_layer.group_discard(self.room, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if isinstance(content, dict) and content.get("type") == "ping":
            await self.send_json({"type": "pong"})

    async def order_changed(self, event):
        await self.send_json({"type": "order_changed", "order": event["order"]})

    @database_sync_to_async
    def is_participant(self, user):
        return participating_orders(user).filter(pk=self.order_id).exists()
