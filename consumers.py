import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from .models import Chat, Message

User = get_user_model()

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.chat_id = self.scope['url_route']['kwargs']['chat_id']
        self.room_group_name = f'chat_{self.chat_id}'
        
        if await self.is_chat_member():
            await self.channel_layer.group_add(
                self.room_group_name,
                self.channel_name
            )
            await self.accept()
            
            await self.send_chat_history()
        else:
            await self.close()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data):
        data = json.loads(text_data)
        message_type = data.get('type')
        
        if message_type == 'chat_message':
            await self.handle_chat_message(data)
        elif message_type == 'typing':
            await self.handle_typing_indicator(data)

    async def handle_chat_message(self, data):
        message_text = data.get('message', '').strip()
        
        if message_text:
            message = await self.save_message(message_text)
            
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'chat_message',
                    'message': await self.message_to_dict(message),
                    'sender_id': self.scope["user"].id
                }
            )

    async def handle_typing_indicator(self, data):
        is_typing = data.get('is_typing', False)
        
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'typing_indicator',
                'user_id': self.scope["user"].id,
                'username': self.scope["user"].get_display_name(),
                'is_typing': is_typing
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'chat_message',
            'message': event['message'],
            'sender_id': event['sender_id']
        }))

    async def typing_indicator(self, event):
        await self.send(text_data=json.dumps({
            'type': 'typing',
            'user_id': event['user_id'],
            'username': event['username'],
            'is_typing': event['is_typing']
        }))

    @database_sync_to_async
    def is_chat_member(self):
        try:
            chat = Chat.objects.get(id=self.chat_id)
            return self.scope["user"] in chat.members.all()
        except Chat.DoesNotExist:
            return False

    @database_sync_to_async
    def save_message(self, text):
        chat = Chat.objects.get(id=self.chat_id)
        message = Message.objects.create(
            chat=chat,
            sender=self.scope["user"],
            text=text,
            file_type='text'
        )
        return message

    @database_sync_to_async
    def message_to_dict(self, message):
        return {
            'id': message.id,
            'text': message.text,
            'sender': message.sender.get_display_name(),
            'sender_avatar': message.sender.get_avatar_url(),
            'timestamp': message.get_formatted_time(),
            'is_own': False,
            'has_file': bool(message.file),
            'file_url': message.get_file_url() if message.file else None,
        }

    @database_sync_to_async
    def get_chat_history(self):
        chat = Chat.objects.get(id=self.chat_id)
        messages = chat.messages.select_related('sender').order_by('timestamp')[:50]
        return [self.message_to_dict(msg) for msg in messages]

    async def send_chat_history(self):
        history = await self.get_chat_history()
        await self.send(text_data=json.dumps({
            'type': 'chat_history',
            'messages': history
        }))

class OnlineStatusConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.status_group = 'online_status'
        
        await self.channel_layer.group_add(
            self.status_group,
            self.channel_name
        )
        await self.accept()
        
        await self.update_online_status(True)

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.status_group,
            self.channel_name
        )
        await self.update_online_status(False)

    async def receive(self, text_data):
        pass

    async def user_status_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'status_update',
            'user_id': event['user_id'],
            'is_online': event['is_online'],
            'last_seen': event.get('last_seen')
        }))

    @database_sync_to_async
    def update_online_status(self, is_online):
        user = self.scope["user"]
        user.update_online_status(is_online)
        
        self.channel_layer.group_send(
            self.status_group,
            {
                'type': 'user_status_update',
                'user_id': user.id,
                'is_online': is_online,
                'last_seen': user.last_seen.isoformat() if not is_online else None
            }
        )