from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser, Chat, Message, UserContact

@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('phone_number', 'username_display', 'user_id', 'is_online', 'phone_verified')
    list_filter = ('is_online', 'phone_verified')
    search_fields = ('phone_number', 'username_display', 'user_id')
    
    fieldsets = (
        (None, {'fields': ('phone_number', 'password')}),
        ('Personal info', {'fields': ('username_display', 'avatar', 'bio')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
        ('Status', {'fields': ('is_online', 'phone_verified')}),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone_number', 'password1', 'password2'),
        }),
    )

@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ('name', 'chat_type', 'created_by', 'created_at')
    list_filter = ('chat_type', 'created_at')
    filter_horizontal = ('members', 'admins')
    search_fields = ('name', 'invite_link')

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('sender', 'chat', 'get_short_text', 'file_type', 'timestamp')
    list_filter = ('timestamp', 'file_type')
    search_fields = ('text', 'sender__phone_number', 'sender__username_display')
    
    def get_short_text(self, obj):
        if obj.text:
            return obj.text[:50] + '...' if len(obj.text) > 50 else obj.text
        return f"[{obj.file_type}] {obj.file.name if obj.file else 'No file'}"
    get_short_text.short_description = 'Сообщение'

@admin.register(UserContact)
class UserContactAdmin(admin.ModelAdmin):
    list_display = ('user', 'contact', 'name', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('user__phone_number', 'contact__phone_number', 'name')