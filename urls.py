from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('register/', views.register_view, name='register'),
    path('verify-phone/', views.verify_phone_view, name='verify_phone'),
    path('select-avatar/', views.select_avatar_view, name='select_avatar'),
    path('complete-profile/', views.complete_profile_view, name='complete_profile'),
    path('login/', views.custom_login_view, name='login'),
    path('logout/', views.custom_logout_view, name='logout'),
    
    # Чаты и архив
    path('chats/', views.chats_view, name='chats'),
    path('archive/', views.archive_view, name='archive'),
    path('chat/<int:chat_id>/', views.chat_detail, name='chat_detail'),
    
    # Управление чатами
    path('chat/<int:chat_id>/toggle-archive/', views.toggle_chat_archive, name='toggle_chat_archive'),
    path('chat/<int:chat_id>/toggle-pin/', views.toggle_chat_pin, name='toggle_chat_pin'),
    path('chat/<int:chat_id>/pin-message/<int:message_id>/', views.pin_message, name='pin_message'),
    path('chat/<int:chat_id>/unpin-message/', views.unpin_message, name='unpin_message'),
    
    # Массовые операции
    path('chats/archive-multiple/', views.archive_multiple_chats, name='archive_multiple_chats'),
    path('chats/restore-multiple/', views.restore_multiple_chats, name='restore_multiple_chats'),
    path('chats/delete-multiple/', views.delete_multiple_chats, name='delete_multiple_chats'),
    path('chats/restore-recent/', views.restore_recently_deleted, name='restore_recently_deleted'),
    
    # Поиск и контакты
    path('search-users/', views.search_users_view, name='search_users'),
    path('create-chat/<int:user_id>/', views.create_chat_view, name='create_chat'),
    path('contacts/', views.contacts_view, name='contacts'),
    
    # Профиль
    path('profile/', views.profile_view, name='profile'),
    path('update-theme/', views.update_theme_view, name='update_theme'),
    
    # API
    path('api/chat/<int:chat_id>/messages/', views.get_messages_api, name='get_messages'),
    
    # Группы и каналы
    path('create-group/', views.create_group_view, name='create_group'),
    path('create-channel/', views.create_channel_view, name='create_channel'),
    path('public-channels/', views.public_channels_view, name='public_channels'),
    path('chat/<int:chat_id>/settings/', views.chat_settings_view, name='chat_settings'),
    path('chat/<int:chat_id>/add-admin/', views.add_admin_view, name='add_admin'),
    path('chat/<int:chat_id>/remove-admin/<int:user_id>/', views.remove_admin_view, name='remove_admin'),
    path('chat/<int:chat_id>/transfer-ownership/', views.transfer_ownership_view, name='transfer_ownership'),
    path('chat/<int:chat_id>/leave/', views.leave_chat_view, name='leave_chat'),
    path('join/<str:invite_link>/', views.join_chat_view, name='join_chat'),
]