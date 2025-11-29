import uuid
import random
import string
import qrcode
from io import BytesIO
from django.core.files import File
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.utils import timezone
from django.db.models.signals import pre_save
from django.dispatch import receiver
from datetime import timedelta

class CustomUser(AbstractUser):
    user_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    
    phone_number = models.CharField(
        max_length=20, 
        unique=True,
        validators=[
            RegexValidator(
                regex='^\\+[1-9]\\d{1,14}$',
                message='Введите номер в международном формате: +79991234567'
            )
        ]
    )
    
    username_display = models.CharField(
        max_length=32,
        unique=True,
        blank=True,
        null=True,
        verbose_name="Username",
        validators=[
            RegexValidator(
                regex='^[a-zA-Z][a-zA-Z0-9_]*$',
                message='Username может содержать только латинские буквы, цифры и подчеркивания'
            )
        ]
    )
    
    # Выбор аватара из популярных мессенджеров
    AVATAR_CHOICES = [
        ('telegram', 'Telegram'),
        ('whatsapp', 'WhatsApp'),
        ('viber', 'Viber'),
        ('signal', 'Signal'),
        ('discord', 'Discord'),
        ('skype', 'Skype'),
        ('messenger', 'Facebook Messenger'),
        ('slack', 'Slack'),
    ]
    avatar_choice = models.CharField(
        max_length=20,
        choices=AVATAR_CHOICES,
        default='telegram',
        verbose_name="Аватар мессенджера"
    )
    
    THEME_CHOICES = [
        ('dark', 'Темная'),
        ('light', 'Светлая'),
        ('system', 'Системная'),
    ]
    theme = models.CharField(
        max_length=10,
        choices=THEME_CHOICES,
        default='dark',
        verbose_name="Тема оформления"
    )
    
    hide_phone_number = models.BooleanField(
        default=False,
        verbose_name="Скрыть номер телефона"
    )
    
    allow_file_sharing = models.BooleanField(
        default=True,
        verbose_name="Разрешить обмен файлами"
    )
    
    referral_code = models.CharField(max_length=8, unique=True, blank=True)
    referred_by = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True)
    referral_bonus = models.IntegerField(default=0)
    
    avatar = models.ImageField(
        upload_to='avatars/%Y/%m/%d/', 
        blank=True, 
        null=True,
        verbose_name="Кастомный аватар"
    )
    bio = models.TextField(max_length=500, blank=True)
    is_online = models.BooleanField(default=False)
    last_seen = models.DateTimeField(default=timezone.now)
    
    phone_verified = models.BooleanField(default=False)
    
    # Новые поля для ботов
    is_bot = models.BooleanField(default=False, verbose_name="Бот")
    bot_token = models.CharField(max_length=255, blank=True, null=True, verbose_name="Токен бота")
    bot_webhook_url = models.CharField(max_length=500, blank=True, null=True, verbose_name="Webhook URL")
    
    # QR код для профиля
    profile_qr_code = models.ImageField(
        upload_to='qr_codes/profiles/%Y/%m/%d/', 
        blank=True, 
        null=True,
        verbose_name="QR код профиля"
    )
    
    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"
        ordering = ['-date_joined']
    
    def save(self, *args, **kwargs):
        if not self.referral_code:
            self.referral_code = self.generate_referral_code()
        
        if self.is_online:
            self.last_seen = timezone.now()
            
        # Генерируем QR код для профиля если его нет
        if not self.profile_qr_code:
            self.generate_profile_qr_code()
            
        super().save(*args, **kwargs)
    
    def generate_referral_code(self):
        while True:
            code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
            if not CustomUser.objects.filter(referral_code=code).exists():
                return code
    
    def generate_profile_qr_code(self):
        if self.profile_qr_code:
            return
            
        qr_data = f"crimson://user/{self.user_id}"
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, 'PNG')
        
        filename = f'profile_qr_{self.user_id}.png'
        self.profile_qr_code.save(filename, File(buffer), save=False)
    
    def update_online_status(self, is_online):
        self.is_online = is_online
        if not is_online:
            self.last_seen = timezone.now()
        self.save(update_fields=['is_online', 'last_seen'])
    
    def get_avatar_url(self):
        if self.avatar and hasattr(self.avatar, 'url'):
            return self.avatar.url
        # Возвращаем стандартный аватар выбранного мессенджера
        return f'/static/avatars/{self.avatar_choice}.png'
    
    def get_display_name(self, for_user=None):
        if for_user and for_user != self:
            contact = UserContact.objects.filter(user=for_user, contact=self).first()
            if contact and contact.name != self.phone_number:
                return contact.name
        
        return self.username_display or self.phone_number
    
    def get_visible_phone_number(self, for_user=None):
        if for_user and for_user == self:
            return self.phone_number
        if self.hide_phone_number:
            return "Скрыт"
        return self.phone_number
    
    def get_short_phone(self):
        if len(self.phone_number) > 8:
            return f"{self.phone_number[:4]}...{self.phone_number[-4:]}"
        return self.phone_number
    
    def get_profile_qr_url(self):
        if self.profile_qr_code and hasattr(self.profile_qr_code, 'url'):
            return self.profile_qr_code.url
        return None
    
    def get_profile_share_url(self):
        return f"crimson://user/{self.user_id}"
    
    def __str__(self):
        return f"{self.phone_number} ({self.get_short_phone()})"

@receiver(pre_save, sender=CustomUser)
def update_last_seen_on_status_change(sender, instance, **kwargs):
    if instance.pk:
        try:
            old_instance = CustomUser.objects.get(pk=instance.pk)
            if old_instance.is_online and not instance.is_online:
                instance.last_seen = timezone.now()
        except CustomUser.DoesNotExist:
            pass

class Chat(models.Model):
    CHAT_TYPES = [
        ('direct', 'Личная переписка'),
        ('group', 'Групповой чат'),
        ('channel', 'Канал'),
    ]
    
    VISIBILITY_CHOICES = [
        ('public', 'Публичный'),
        ('private', 'Приватный'),
        ('invite_only', 'Только по приглашению'),
    ]
    
    name = models.CharField(max_length=100, verbose_name="Название")
    description = models.TextField(max_length=500, blank=True, verbose_name="Описание")
    chat_type = models.CharField(max_length=10, choices=CHAT_TYPES, default='direct', verbose_name="Тип чата")
    visibility = models.CharField(max_length=15, choices=VISIBILITY_CHOICES, default='private', verbose_name="Видимость")
    
    # Новые поля для архива
    is_archived = models.BooleanField(default=False, verbose_name="В архиве")
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        CustomUser, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='archived_chats',
        verbose_name="Архивировал"
    )
    
    members = models.ManyToManyField(CustomUser, related_name='chats')
    admins = models.ManyToManyField(CustomUser, related_name='admin_chats', blank=True)
    created_by = models.ForeignKey(
        CustomUser, 
        on_delete=models.CASCADE, 
        related_name='created_chats',
        null=True,
        blank=True,
        verbose_name="Создатель"
    )
    
    # Ссылки и коды
    invite_link = models.CharField(max_length=100, blank=True, null=True, unique=True, verbose_name="Ссылка-приглашение")
    qr_code = models.ImageField(
        upload_to='qr_codes/chats/%Y/%m/%d/', 
        blank=True, 
        null=True,
        verbose_name="QR код"
    )
    
    # Настройки для каналов
    is_broadcast = models.BooleanField(default=False, verbose_name="Только рассылка (для каналов)")
    
    # Настройки для групп
    max_members = models.IntegerField(default=1000, verbose_name="Максимум участников")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    avatar = models.ImageField(
        upload_to='chat_avatars/%Y/%m/%d/', 
        blank=True, 
        null=True,
        verbose_name="Аватар чата"
    )
    
    class Meta:
        verbose_name = "Чат"
        verbose_name_plural = "Чаты"
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['is_archived', 'updated_at']),
        ]
    
    def save(self, *args, **kwargs):
        # Генерируем invite_link только для групп и каналов
        if not self.invite_link and self.chat_type in ['group', 'channel']:
            self.invite_link = self.generate_invite_link()
        
        # Для каналов обязательно должен быть аватар
        if self.chat_type == 'channel' and not self.avatar:
            raise ValueError("Канал должен иметь аватар")
        
        # Генерируем QR код для каналов
        if self.chat_type == 'channel' and not self.qr_code:
            self.generate_qr_code()
            
        super().save(*args, **kwargs)
    
    def generate_invite_link(self):
        while True:
            code = ''.join(random.choices(string.ascii_letters + string.digits, k=16))
            if not Chat.objects.filter(invite_link=code).exists():
                return code
    
    def generate_qr_code(self):
        if self.qr_code or self.chat_type != 'channel':
            return
            
        qr_data = f"crimson://channel/{self.invite_link}"
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, 'PNG')
        
        filename = f'channel_qr_{self.invite_link}.png'
        self.qr_code.save(filename, File(buffer), save=False)
    
    def __str__(self):
        return f"{self.name} ({self.get_chat_type_display()})"
    
    def get_last_message(self):
        return self.messages.last()
    
    def get_unread_count(self, user):
        return 0
    
    def get_display_name(self, for_user):
        if self.chat_type == 'direct':
            other_user = self.members.exclude(id=for_user.id).first()
            if other_user:
                return other_user.get_display_name(for_user)
        return self.name
    
    def get_chat_avatar_url(self, for_user):
        if self.avatar:
            return self.avatar.url
        
        if self.chat_type == 'direct':
            other_user = self.members.exclude(id=for_user.id).first()
            if other_user:
                return other_user.get_avatar_url()
        
        # Для групповых чатов и каналов
        if self.chat_type == 'group':
            return '/static/avatars/group_default.png'
        elif self.chat_type == 'channel':
            return '/static/avatars/channel_default.png'
        
        return '/static/avatars/default.png'
    
    def add_message(self, sender, text, file=None, file_type='text'):
        if self.chat_type == 'channel' and self.is_broadcast and not self.admins.filter(id=sender.id).exists():
            raise PermissionError("Только администраторы могут отправлять сообщения в канал с режимом рассылки")
        
        message = Message.objects.create(
            chat=self,
            sender=sender,
            text=text,
            file=file,
            file_type=file_type
        )
        self.updated_at = timezone.now()
        self.save(update_fields=['updated_at'])
        return message
    
    def can_add_admin(self, user):
        """Проверяет можно ли добавить нового администратора"""
        if user != self.created_by:
            return False
            
        if self.chat_type == 'group':
            return self.admins.count() < 2
        elif self.chat_type == 'channel':
            return self.admins.count() < 5
        return False
    
    def is_admin(self, user):
        """Проверяет является ли пользователь администратором"""
        return self.admins.filter(id=user.id).exists() or user == self.created_by
    
    def is_creator(self, user):
        """Проверяет является ли пользователь создателем"""
        return user == self.created_by
    
    def can_send_messages(self, user):
        """Проверяет может ли пользователь отправлять сообщения"""
        if self.chat_type == 'channel' and self.is_broadcast:
            return self.is_admin(user)
        return True
    
    def transfer_ownership(self, new_owner, current_user):
        """Передача прав создателя"""
        if current_user != self.created_by:
            raise PermissionError("Только создатель может передать права")
        
        self.created_by = new_owner
        self.admins.remove(new_owner)  # Убираем из админов если был
        self.save()
    
    def archive(self, user):
        """Архивирует чат"""
        self.is_archived = True
        self.archived_at = timezone.now()
        self.archived_by = user
        self.save()
    
    def unarchive(self):
        """Восстанавливает чат из архива"""
        self.is_archived = False
        self.archived_at = None
        self.archived_by = None
        self.save()
    
    def get_qr_code_url(self):
        if self.qr_code and hasattr(self.qr_code, 'url'):
            return self.qr_code.url
        return None
    
    def get_invite_url(self):
        if self.invite_link:
            return f"/join/{self.invite_link}/"
        return None

class Message(models.Model):
    MESSAGE_TYPES = [
        ('text', 'Текст'),
        ('image', 'Изображение'),
        ('video', 'Видео'),
        ('audio', 'Аудио'),
        ('file', 'Файл'),
    ]
    
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='sent_messages')
    text = models.TextField(blank=True)
    file = models.FileField(upload_to='message_files/%Y/%m/%d/', blank=True, null=True)
    file_type = models.CharField(max_length=10, choices=MESSAGE_TYPES, default='text')
    
    # Новые поля для автоудаления файлов
    file_uploaded_at = models.DateTimeField(default=timezone.now)
    is_pinned = models.BooleanField(default=False)
    will_be_deleted = models.BooleanField(default=True)
    
    timestamp = models.DateTimeField(default=timezone.now)
    edited_at = models.DateTimeField(null=True, blank=True)
    is_edited = models.BooleanField(default=False)
    
    # Для каналов - информация о редактировании администратором
    edited_by_admin = models.ForeignKey(
        CustomUser, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='edited_messages'
    )
    
    class Meta:
        verbose_name = "Сообщение"
        verbose_name_plural = "Сообщения"
        ordering = ['timestamp']
        indexes = [
            models.Index(fields=['chat', 'timestamp']),
            models.Index(fields=['sender', 'timestamp']),
            models.Index(fields=['file_uploaded_at', 'will_be_deleted']),
        ]
    
    def __str__(self):
        return f"{self.sender.phone_number}: {self.get_short_text()}"
    
    def get_short_text(self):
        if self.file:
            return f"Файл: {self.file.name}"
        return self.text[:50] + "..." if len(self.text) > 50 else self.text
    
    def get_formatted_time(self):
        return self.timestamp.strftime('%H:%M')
    
    def get_full_time(self):
        return self.timestamp.strftime('%d.%m.%Y %H:%M')
    
    def edit_message(self, new_text, edited_by=None):
        self.text = new_text
        self.edited_at = timezone.now()
        self.is_edited = True
        if edited_by:
            self.edited_by_admin = edited_by
        self.save(update_fields=['text', 'edited_at', 'is_edited', 'edited_by_admin'])
    
    def get_file_url(self):
        if self.file:
            return self.file.url
        return None
    
    def get_file_name(self):
        if self.file:
            return self.file.name.split('/')[-1]
        return None
    
    def get_file_extension(self):
        if self.file:
            return self.file.name.split('.')[-1].lower()
        return None
    
    def should_delete_file(self):
        """Проверяет, нужно ли удалить файл (прошло 7 дней и не закреплен)"""
        if not self.file or self.is_pinned or not self.will_be_deleted:
            return False
        return timezone.now() - self.file_uploaded_at > timedelta(days=7)
    
    def pin_message(self, user):
        """Закрепляет сообщение"""
        # Убираем предыдущее закрепленное сообщение в этом чате
        PinnedMessage.objects.filter(chat=self.chat).delete()
        
        # Создаем новое закрепленное сообщение
        PinnedMessage.objects.create(
            chat=self.chat,
            message=self,
            pinned_by=user
        )
        self.is_pinned = True
        self.save(update_fields=['is_pinned'])
    
    def unpin_message(self):
        """Открепляет сообщение"""
        PinnedMessage.objects.filter(message=self).delete()
        self.is_pinned = False
        self.save(update_fields=['is_pinned'])
    
    def to_dict(self, for_user=None):
        return {
            'id': self.id,
            'sender': self.sender.get_display_name(for_user) if for_user else self.sender.phone_number,
            'sender_avatar': self.sender.get_avatar_url(),
            'text': self.text,
            'timestamp': self.get_formatted_time(),
            'full_time': self.get_full_time(),
            'is_own': for_user and self.sender == for_user,
            'is_edited': self.is_edited,
            'is_pinned': self.is_pinned,
            'has_file': bool(self.file),
            'file_url': self.get_file_url(),
            'file_name': self.get_file_name(),
            'file_type': self.file_type,
        }

class UserContact(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='user_contacts')
    contact = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='added_by_users')
    name = models.CharField(max_length=100, verbose_name="Имя в контактах")
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['user', 'contact']
        verbose_name = "Контакт"
        verbose_name_plural = "Контакты"
        ordering = ['name']
    
    def __str__(self):
        return f"{self.user.phone_number} → {self.contact.phone_number} ({self.name})"
    
    def save(self, *args, **kwargs):
        if not self.name:
            self.name = self.contact.phone_number
        super().save(*args, **kwargs)

# Модели для закрепленных сообщений и чатов
class PinnedMessage(models.Model):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='pinned_messages')
    message = models.ForeignKey(Message, on_delete=models.CASCADE)
    pinned_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    pinned_at = models.DateTimeField(auto_now_add=True)
    order = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['order', '-pinned_at']
        unique_together = ['chat', 'message']
        verbose_name = "Закрепленное сообщение"
        verbose_name_plural = "Закрепленные сообщения"

class PinnedChat(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='pinned_chats')
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE)
    pinned_at = models.DateTimeField(auto_now_add=True)
    order = models.IntegerField(default=0)
    
    class Meta:
        unique_together = ['user', 'chat']
        ordering = ['order', '-pinned_at']
        verbose_name = "Закрепленный чат"
        verbose_name_plural = "Закрепленные чаты"
    
    def save(self, *args, **kwargs):
        # Проверяем лимит в 5 закрепленных чатов
        user_pinned_count = PinnedChat.objects.filter(user=self.user).count()
        if user_pinned_count >= 5 and not self.pk:
            raise ValueError("Можно закрепить не более 5 чатов")
        super().save(*args, **kwargs)

# Модель для ботов
class Bot(models.Model):
    BOT_TYPES = [
        ('simple', 'Простой бот'),
        ('webhook', 'Бот с webhook'),
        ('ai', 'AI бот'),
    ]
    
    name = models.CharField(max_length=100, verbose_name="Название бота")
    username = models.CharField(max_length=32, unique=True, verbose_name="Username бота")
    token = models.CharField(max_length=255, unique=True, verbose_name="Токен бота")
    bot_type = models.CharField(max_length=10, choices=BOT_TYPES, default='simple', verbose_name="Тип бота")
    description = models.TextField(max_length=500, blank=True, verbose_name="Описание бота")
    webhook_url = models.CharField(max_length=500, blank=True, null=True, verbose_name="Webhook URL")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    created_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='created_bots')
    created_at = models.DateTimeField(auto_now_add=True)
    
    # Настройки бота
    can_join_groups = models.BooleanField(default=True, verbose_name="Может вступать в группы")
    can_read_messages = models.BooleanField(default=True, verbose_name="Может читать сообщения")
    can_send_messages = models.BooleanField(default=True, verbose_name="Может отправлять сообщения")
    
    class Meta:
        verbose_name = "Бот"
        verbose_name_plural = "Боты"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"@{self.username} ({self.name})"
    
    def save(self, *args, **kwargs):
        # Создаем пользователя-бота при создании бота
        if not self.pk:
            bot_user, created = CustomUser.objects.get_or_create(
                username_display=self.username,
                defaults={
                    'username': self.username,
                    'is_bot': True,
                    'bot_token': self.token,
                    'bot_webhook_url': self.webhook_url,
                }
            )
            if created:
                bot_user.set_password(self.token)
                bot_user.save()
        
        super().save(*args, **kwargs)

# Модель для связи ботов и чатов
class BotChat(models.Model):
    bot = models.ForeignKey(Bot, on_delete=models.CASCADE, related_name='chat_assignments')
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='bot_assignments')
    added_by = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='added_bots')
    added_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True, verbose_name="Бот активен в чате")
    
    # Права бота в чате
    can_read_messages = models.BooleanField(default=True, verbose_name="Может читать сообщения")
    can_send_messages = models.BooleanField(default=True, verbose_name="Может отправлять сообщения")
    can_manage_chat = models.BooleanField(default=False, verbose_name="Может управлять чатом")
    
    class Meta:
        unique_together = ['bot', 'chat']
        verbose_name = "Бот в чате"
        verbose_name_plural = "Боты в чатах"
    
    def __str__(self):
        return f"{self.bot.name} в {self.chat.name}"