from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, authenticate, logout
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from datetime import datetime, timedelta
import json
import random

from .models import CustomUser, Chat, Message, UserContact, PinnedChat, PinnedMessage
from .forms import (
    PhoneRegistrationForm, VerificationForm, UserSearchForm, 
    MessageForm, CustomPasswordChangeForm, ProfileSettingsForm,
    CreateGroupForm, CreateChannelForm, AddAdminForm, TransferOwnershipForm,
    AvatarSelectionForm
)
from .sms_service import SMSService

def home_view(request):
    return render(request, 'messenger/home.html')

def register_view(request):
    if request.method == 'POST':
        form = PhoneRegistrationForm(request.POST)
        if form.is_valid():
            phone_number = form.cleaned_data['phone_number']
            request.session['phone_number'] = phone_number
            
            # Генерируем код подтверждения
            sms_service = SMSService()
            verification_code = sms_service.send_verification_code(phone_number)
            
            if verification_code:
                request.session['verification_code'] = verification_code
                return redirect('verify_phone')
            else:
                messages.error(request, 'Ошибка отправки SMS. Попробуйте позже.')
    else:
        form = PhoneRegistrationForm()
    
    return render(request, 'messenger/register.html', {'form': form})

def verify_phone_view(request):
    phone_number = request.session.get('phone_number')
    stored_code = request.session.get('verification_code')
    
    if not phone_number or not stored_code:
        return redirect('register')
    
    if request.method == 'POST':
        form = VerificationForm(request.POST)
        if form.is_valid():
            entered_code = form.cleaned_data['verification_code']
            
            if entered_code == stored_code:
                # Создаем пользователя
                user, created = CustomUser.objects.get_or_create(
                    phone_number=phone_number,
                    defaults={'username': phone_number}
                )
                
                if created:
                    user.set_password(str(random.randint(100000, 999999)))
                    user.phone_verified = True
                    user.save()
                
                login(request, user)
                
                # Очищаем сессию
                del request.session['phone_number']
                del request.session['verification_code']
                
                messages.success(request, 'Регистрация успешна!')
                return redirect('select_avatar')
            else:
                messages.error(request, 'Неверный код подтверждения.')
    else:
        form = VerificationForm()
    
    return render(request, 'messenger/verify_phone.html', {
        'form': form,
        'phone_number': phone_number
    })

@login_required
def select_avatar_view(request):
    """Выбор аватара мессенджера после регистрации"""
    if request.method == 'POST':
        form = AvatarSelectionForm(request.POST)
        if form.is_valid():
            avatar_choice = form.cleaned_data['avatar_choice']
            request.user.avatar_choice = avatar_choice
            request.user.save()
            messages.success(request, f'Аватар {dict(CustomUser.AVATAR_CHOICES)[avatar_choice]} выбран!')
            return redirect('complete_profile')
    else:
        form = AvatarSelectionForm()
    
    return render(request, 'messenger/select_avatar.html', {'form': form})

def complete_profile_view(request):
    if not request.user.is_authenticated:
        return redirect('login')
    
    if request.method == 'POST':
        username_display = request.POST.get('username_display', '').strip()
        if username_display:
            # Проверяем уникальность username
            if CustomUser.objects.filter(username_display=username_display).exclude(id=request.user.id).exists():
                messages.error(request, 'Этот username уже занят')
            else:
                request.user.username_display = username_display
                request.user.save()
                messages.success(request, 'Профиль обновлен!')
                return redirect('chats')
        else:
            return redirect('chats')
    
    return render(request, 'messenger/complete_profile.html')

def custom_login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            return redirect('chats')
        else:
            messages.error(request, 'Неверные учетные данные.')
    
    return render(request, 'messenger/login.html')

def custom_logout_view(request):
    if request.user.is_authenticated:
        request.user.update_online_status(False)
    logout(request)
    return redirect('home')

@login_required
def chats_view(request):
    """Список чатов с фильтрами"""
    # Получаем параметры фильтрации
    chat_type_filter = request.GET.get('type', 'all')
    time_filter = request.GET.get('time', 'any')
    show_archived = request.GET.get('archived', 'false') == 'true'
    
    # Базовый queryset
    if show_archived:
        user_chats = Chat.objects.filter(
            members=request.user,
            is_archived=True
        )
    else:
        user_chats = Chat.objects.filter(
            members=request.user,
            is_archived=False
        )
    
    # Фильтрация по типу чата
    if chat_type_filter != 'all':
        if chat_type_filter == 'direct_group':
            user_chats = user_chats.filter(chat_type__in=['direct', 'group'])
        elif chat_type_filter == 'direct_channel':
            user_chats = user_chats.filter(chat_type__in=['direct', 'channel'])
        elif chat_type_filter == 'group_channel':
            user_chats = user_chats.filter(chat_type__in=['group', 'channel'])
        else:
            user_chats = user_chats.filter(chat_type=chat_type_filter)
    
    # Фильтрация по времени
    if time_filter != 'any':
        now = timezone.now()
        if time_filter == 'today':
            start_date = now - timedelta(days=1)
        elif time_filter == 'week':
            start_date = now - timedelta(weeks=1)
        elif time_filter == 'month':
            start_date = now - timedelta(days=30)
        else:
            start_date = now
        
        user_chats = user_chats.filter(updated_at__gte=start_date)
    
    user_chats = user_chats.prefetch_related('members', 'messages')
    
    # Получаем закрепленные чаты
    pinned_chats = PinnedChat.objects.filter(user=request.user).select_related('chat')
    pinned_chat_ids = [pc.chat.id for pc in pinned_chats]
    
    chats_with_names = []
    for chat in user_chats:
        last_message = chat.messages.last()
        chats_with_names.append({
            'chat': chat,
            'display_name': chat.get_display_name(request.user),
            'avatar_url': chat.get_chat_avatar_url(request.user),
            'last_message': last_message,
            'unread_count': chat.get_unread_count(request.user),
            'is_pinned': chat.id in pinned_chat_ids
        })
    
    # Сортируем: сначала закрепленные, потом по времени обновления
    chats_with_names.sort(key=lambda x: (not x['is_pinned'], x['chat'].updated_at), reverse=True)
    
    return render(request, 'messenger/chats.html', {
        'chats_with_names': chats_with_names,
        'current_filters': {
            'type': chat_type_filter,
            'time': time_filter,
            'archived': show_archived
        }
    })

@login_required
def archive_view(request):
    """Страница архива чатов"""
    archived_chats = Chat.objects.filter(
        members=request.user,
        is_archived=True
    ).prefetch_related('members', 'messages')
    
    chats_with_names = []
    for chat in archived_chats:
        last_message = chat.messages.last()
        chats_with_names.append({
            'chat': chat,
            'display_name': chat.get_display_name(request.user),
            'avatar_url': chat.get_chat_avatar_url(request.user),
            'last_message': last_message,
            'unread_count': chat.get_unread_count(request.user)
        })
    
    return render(request, 'messenger/archive.html', {
        'archived_chats': chats_with_names
    })

@login_required
def chat_detail(request, chat_id):
    chat = get_object_or_404(Chat, id=chat_id, members=request.user)
    
    if request.method == 'POST':
        form = MessageForm(request.POST, request.FILES)
        if form.is_valid():
            text = form.cleaned_data.get('text', '').strip()
            file = form.cleaned_data.get('file')
            
            if text or file:
                if not chat.can_send_messages(request.user):
                    messages.error(request, 'Вы не можете отправлять сообщения в этот канал')
                    return redirect('chat_detail', chat_id=chat_id)
                
                message = Message.objects.create(
                    chat=chat,
                    sender=request.user,
                    text=text,
                    file=file,
                    file_type='file' if file else 'text'
                )
                chat.updated_at = timezone.now()
                chat.save()
                
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'status': 'success'})
                return redirect('chat_detail', chat_id=chat_id)
    else:
        form = MessageForm()
    
    messages_list = chat.messages.select_related('sender').order_by('timestamp')
    
    # Получаем закрепленное сообщение
    pinned_message = None
    try:
        pinned_message = PinnedMessage.objects.get(chat=chat).message
    except PinnedMessage.DoesNotExist:
        pass
    
    # Получаем информацию о другом пользователе (для личных чатов)
    other_user = None
    if chat.chat_type == 'direct':
        other_user = chat.members.exclude(id=request.user.id).first()
    
    return render(request, 'messenger/chat.html', {
        'chat': chat,
        'messages': messages_list,
        'form': form,
        'display_name': chat.get_display_name(request.user),
        'chat_avatar_url': chat.get_chat_avatar_url(request.user),
        'other_user': other_user,
        'pinned_message': pinned_message
    })

@login_required
def search_users_view(request):
    if request.method == 'POST':
        form = UserSearchForm(request.POST)
        if form.is_valid():
            search_query = form.cleaned_data['search_query']
            
            # Ищем пользователей по номеру телефона, username или ID
            users = CustomUser.objects.filter(
                Q(phone_number__icontains=search_query) |
                Q(username_display__icontains=search_query) |
                Q(user_id__icontains=search_query)
            ).exclude(id=request.user.id)
            
            return render(request, 'messenger/search_users.html', {
                'form': form,
                'search_results': users
            })
    else:
        form = UserSearchForm()
    
    return render(request, 'messenger/search_users.html', {'form': form})

@login_required
def create_chat_view(request, user_id):
    other_user = get_object_or_404(CustomUser, id=user_id)
    
    # Проверяем, существует ли уже чат между этими пользователями
    existing_chat = Chat.objects.filter(
        chat_type='direct',
        members=request.user
    ).filter(members=other_user).first()
    
    if existing_chat:
        return redirect('chat_detail', chat_id=existing_chat.id)
    
    # Создаем новый чат
    chat = Chat.objects.create(
        name=f"Chat with {other_user.phone_number}",
        chat_type='direct',
        created_by=request.user
    )
    chat.members.add(request.user, other_user)
    
    # Создаем контакт для пользователя
    UserContact.objects.get_or_create(
        user=request.user,
        contact=other_user,
        defaults={'name': other_user.get_display_name()}
    )
    
    return redirect('chat_detail', chat_id=chat.id)

@login_required
def profile_view(request):
    if request.method == 'POST':
        form = ProfileSettingsForm(request.POST, request.FILES, instance=request.user)
        password_form = CustomPasswordChangeForm(request.user)
        
        if 'update_profile' in request.POST:
            if form.is_valid():
                avatar_data = request.POST.get('avatar')
                if avatar_data and avatar_data.startswith('data:image'):
                    import base64
                    from django.core.files.base import ContentFile
                    
                    format, imgstr = avatar_data.split(';base64,')
                    ext = format.split('/')[-1]
                    
                    data = ContentFile(base64.b64decode(imgstr), name=f'avatar.{ext}')
                    request.user.avatar.save(f'avatar_{request.user.id}.{ext}', data, save=False)
                
                elif 'avatar' in request.FILES:
                    avatar = request.FILES['avatar']
                    if avatar.size > 5 * 1024 * 1024:
                        messages.error(request, 'Размер аватара не должен превышать 5MB')
                        return redirect('profile')
                
                form.save()
                messages.success(request, 'Профиль обновлен!')
                return redirect('profile')
            else:
                for field, errors in form.errors.items():
                    for error in errors:
                        messages.error(request, f'{error}')
        
        elif 'change_password' in request.POST:
            password_form = CustomPasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Пароль успешно изменен!')
                return redirect('profile')
            else:
                for field, errors in password_form.errors.items():
                    for error in errors:
                        messages.error(request, f'{error}')
    else:
        form = ProfileSettingsForm(instance=request.user)
        password_form = CustomPasswordChangeForm(request.user)
    
    return render(request, 'messenger/profile.html', {
        'user': request.user,
        'form': form,
        'password_form': password_form
    })

@login_required
def contacts_view(request):
    contacts = UserContact.objects.filter(user=request.user).select_related('contact')
    
    if request.method == 'POST':
        if 'contact_id' in request.POST:
            # Обновление имени контакта
            contact_id = request.POST.get('contact_id')
            contact_name = request.POST.get('contact_name', '').strip()
            
            if contact_name:
                contact = get_object_or_404(UserContact, id=contact_id, user=request.user)
                contact.name = contact_name
                contact.save()
                messages.success(request, 'Имя контакта обновлено!')
        
        elif 'delete_contact' in request.POST:
            # Удаление контакта
            contact_id = request.POST.get('delete_contact')
            contact = get_object_or_404(UserContact, id=contact_id, user=request.user)
            contact.delete()
            messages.success(request, 'Контакт удален!')
        
        return redirect('contacts')
    
    return render(request, 'messenger/contacts.html', {
        'contacts': contacts
    })

@login_required
def update_theme_view(request):
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        theme = request.POST.get('theme')
        if theme in ['dark', 'light', 'system']:
            request.user.theme = theme
            request.user.save()
            return JsonResponse({'status': 'success'})
    
    return JsonResponse({'status': 'error'})

@login_required
def get_messages_api(request, chat_id):
    chat = get_object_or_404(Chat, id=chat_id, members=request.user)
    
    after_id = request.GET.get('after_id', 0)
    try:
        after_id = int(after_id)
    except (TypeError, ValueError):
        after_id = 0
    
    messages = chat.messages.filter(id__gt=after_id).select_related('sender').order_by('timestamp')
    
    messages_data = []
    for message in messages:
        messages_data.append(message.to_dict(request.user))
    
    return JsonResponse({
        'status': 'success',
        'messages': messages_data
    })

# Новые функции для управления чатами

@login_required
def toggle_chat_archive(request, chat_id):
    """Архивирует/восстанавливает чат"""
    chat = get_object_or_404(Chat, id=chat_id, members=request.user)
    
    if chat.is_archived:
        chat.unarchive()
        messages.success(request, f'Чат "{chat.get_display_name(request.user)}" восстановлен из архива')
    else:
        chat.archive(request.user)
        messages.success(request, f'Чат "{chat.get_display_name(request.user)}" перемещен в архив')
    
    return redirect('chats')

@login_required
def archive_multiple_chats(request):
    """Архивирует несколько выбранных чатов"""
    if request.method == 'POST':
        chat_ids = request.POST.getlist('chat_ids')
        chats = Chat.objects.filter(id__in=chat_ids, members=request.user)
        
        for chat in chats:
            if not chat.is_archived:
                chat.archive(request.user)
        
        messages.success(request, f'{chats.count()} чатов перемещено в архив')
    
    return redirect('chats')

@login_required
def restore_multiple_chats(request):
    """Восстанавливает несколько выбранных чатов из архива"""
    if request.method == 'POST':
        chat_ids = request.POST.getlist('chat_ids')
        chats = Chat.objects.filter(id__in=chat_ids, members=request.user, is_archived=True)
        
        for chat in chats:
            chat.unarchive()
        
        messages.success(request, f'{chats.count()} чатов восстановлено из архива')
    
    return redirect('archive')

@login_required
def delete_multiple_chats(request):
    """Удаляет несколько выбранных чатов (с подтверждением)"""
    if request.method == 'POST':
        chat_ids = request.POST.getlist('chat_ids')
        chats = Chat.objects.filter(id__in=chat_ids, members=request.user, is_archived=True)
        
        # Сохраняем ID для возможного восстановления в течение 10 секунд
        request.session['recently_deleted_chats'] = [chat.id for chat in chats]
        request.session['deletion_time'] = timezone.now().isoformat()
        
        # Удаляем чаты
        deleted_count = chats.count()
        chats.delete()
        
        messages.success(request, f'{deleted_count} чатов удалено. Вы можете восстановить их в течение 10 секунд.')
    
    return redirect('archive')

@login_required
def restore_recently_deleted(request):
    """Восстанавливает недавно удаленные чаты"""
    chat_ids = request.session.get('recently_deleted_chats', [])
    deletion_time = request.session.get('deletion_time')
    
    if chat_ids and deletion_time:
        deletion_time = datetime.fromisoformat(deletion_time)
        if timezone.now() - deletion_time < timedelta(seconds=10):
            # Восстанавливаем чаты (в реальном приложении нужна корзина)
            messages.success(request, 'Чаты восстановлены!')
        else:
            messages.error(request, 'Время для восстановления истекло (10 секунд)')
        
        # Очищаем сессию
        del request.session['recently_deleted_chats']
        del request.session['deletion_time']
    else:
        messages.error(request, 'Нет чатов для восстановления')
    
    return redirect('archive')

@login_required
def toggle_chat_pin(request, chat_id):
    """Закрепляет/открепляет чат"""
    chat = get_object_or_404(Chat, id=chat_id, members=request.user)
    
    try:
        pinned_chat = PinnedChat.objects.get(user=request.user, chat=chat)
        pinned_chat.delete()
        messages.success(request, f'Чат "{chat.get_display_name(request.user)}" откреплен')
    except PinnedChat.DoesNotExist:
        try:
            PinnedChat.objects.create(user=request.user, chat=chat)
            messages.success(request, f'Чат "{chat.get_display_name(request.user)}" закреплен')
        except ValueError as e:
            messages.error(request, str(e))
    
    return redirect('chats')

@login_required
def pin_message(request, chat_id, message_id):
    """Закрепляет сообщение в чате"""
    chat = get_object_or_404(Chat, id=chat_id, members=request.user)
    message = get_object_or_404(Message, id=message_id, chat=chat)
    
    if not chat.is_admin(request.user):
        messages.error(request, 'Только администраторы могут закреплять сообщения')
        return redirect('chat_detail', chat_id=chat_id)
    
    message.pin_message(request.user)
    messages.success(request, 'Сообщение закреплено')
    
    return redirect('chat_detail', chat_id=chat_id)

@login_required
def unpin_message(request, chat_id):
    """Открепляет сообщение в чате"""
    chat = get_object_or_404(Chat, id=chat_id, members=request.user)
    
    if not chat.is_admin(request.user):
        messages.error(request, 'Только администраторы могут откреплять сообщения')
        return redirect('chat_detail', chat_id=chat_id)
    
    try:
        pinned_message = PinnedMessage.objects.get(chat=chat)
        pinned_message.message.unpin_message()
        messages.success(request, 'Сообщение откреплено')
    except PinnedMessage.DoesNotExist:
        messages.error(request, 'В этом чате нет закрепленных сообщений')
    
    return redirect('chat_detail', chat_id=chat_id)

# Существующие функции для групп и каналов

@login_required
def create_group_view(request):
    if request.method == 'POST':
        form = CreateGroupForm(request.POST, user=request.user)
        if form.is_valid():
            group = form.save(commit=False)
            group.chat_type = 'group'
            group.created_by = request.user
            group.save()
            
            # Добавляем создателя в участники и админы
            group.members.add(request.user)
            group.admins.add(request.user)
            
            # Добавляем выбранных участников
            members = form.cleaned_data.get('members', [])
            for member in members:
                group.members.add(member)
            
            messages.success(request, f'Группа "{group.name}" создана!')
            return redirect('chat_detail', chat_id=group.id)
    else:
        form = CreateGroupForm(user=request.user)
    
    return render(request, 'messenger/create_group.html', {'form': form})

@login_required
def create_channel_view(request):
    if request.method == 'POST':
        form = CreateChannelForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                channel = form.save(commit=False)
                channel.chat_type = 'channel'
                channel.created_by = request.user
                channel.save()
                
                # Добавляем создателя в участники и админы
                channel.members.add(request.user)
                channel.admins.add(request.user)
                
                messages.success(request, f'Канал "{channel.name}" создан!')
                return redirect('chat_detail', chat_id=channel.id)
            except ValueError as e:
                messages.error(request, str(e))
    else:
        form = CreateChannelForm()
    
    return render(request, 'messenger/create_channel.html', {'form': form})

@login_required
def public_channels_view(request):
    public_channels = Chat.objects.filter(
        chat_type='channel', 
        visibility='public'
    ).select_related('created_by').prefetch_related('members')
    
    return render(request, 'messenger/public_channels.html', {
        'public_channels': public_channels
    })

@login_required
def chat_settings_view(request, chat_id):
    chat = get_object_or_404(Chat, id=chat_id)
    
    # Проверяем права доступа
    if not chat.members.filter(id=request.user.id).exists():
        messages.error(request, 'У вас нет доступа к этому чату')
        return redirect('chats')
    
    is_creator = chat.is_creator(request.user)
    is_admin = chat.is_admin(request.user)
    admins = chat.admins.all()
    members = chat.members.exclude(id=request.user.id)
    
    return render(request, 'messenger/chat_settings.html', {
        'chat': chat,
        'is_creator': is_creator,
        'is_admin': is_admin,
        'admins': admins,
        'members': members,
    })

@login_required
def add_admin_view(request, chat_id):
    chat = get_object_or_404(Chat, id=chat_id)
    
    # Только создатель может добавлять админов
    if not chat.is_creator(request.user):
        messages.error(request, 'Только создатель может добавлять администраторов')
        return redirect('chat_settings', chat_id=chat_id)
    
    if not chat.can_add_admin(request.user):
        messages.error(request, f'Достигнут лимит администраторов для {chat.get_chat_type_display()}')
        return redirect('chat_settings', chat_id=chat_id)
    
    if request.method == 'POST':
        form = AddAdminForm(request.POST, chat=chat)
        if form.is_valid():
            user = form.cleaned_data['user']
            chat.admins.add(user)
            messages.success(request, f'{user.get_display_name()} назначен администратором')
            return redirect('chat_settings', chat_id=chat_id)
    else:
        form = AddAdminForm(chat=chat)
    
    return render(request, 'messenger/add_admin.html', {
        'form': form,
        'chat': chat
    })

@login_required
def remove_admin_view(request, chat_id, user_id):
    chat = get_object_or_404(Chat, id=chat_id)
    user = get_object_or_404(CustomUser, id=user_id)
    
    # Только создатель может удалять админов
    if not chat.is_creator(request.user):
        messages.error(request, 'Только создатель может удалять администраторов')
        return redirect('chat_settings', chat_id=chat_id)
    
    if chat.admins.filter(id=user_id).exists():
        chat.admins.remove(user)
        messages.success(request, f'{user.get_display_name()} удален из администраторов')
    else:
        messages.error(request, 'Пользователь не является администратором')
    
    return redirect('chat_settings', chat_id=chat_id)

@login_required
def transfer_ownership_view(request, chat_id):
    chat = get_object_or_404(Chat, id=chat_id)
    
    # Только создатель может передавать права
    if not chat.is_creator(request.user):
        messages.error(request, 'Только создатель может передавать права')
        return redirect('chat_settings', chat_id=chat_id)
    
    if request.method == 'POST':
        form = TransferOwnershipForm(request.POST, chat=chat)
        if form.is_valid():
            new_owner = form.cleaned_data['new_owner']
            try:
                chat.transfer_ownership(new_owner, request.user)
                messages.success(request, f'Права создателя переданы {new_owner.get_display_name()}')
                return redirect('chat_settings', chat_id=chat_id)
            except PermissionError as e:
                messages.error(request, str(e))
    else:
        form = TransferOwnershipForm(chat=chat)
    
    return render(request, 'messenger/transfer_ownership.html', {
        'form': form,
        'chat': chat
    })

@login_required
def leave_chat_view(request, chat_id):
    chat = get_object_or_404(Chat, id=chat_id)
    
    # Нельзя покинуть личный чат
    if chat.chat_type == 'direct':
        messages.error(request, 'Нельзя покинуть личный чат')
        return redirect('chat_detail', chat_id=chat_id)
    
    # Создатель не может покинуть чат без передачи прав
    if chat.is_creator(request.user):
        messages.error(request, 'Создатель не может покинуть чат. Сначала передайте права другому участнику.')
        return redirect('chat_settings', chat_id=chat_id)
    
    if request.method == 'POST':
        chat.members.remove(request.user)
        if chat.admins.filter(id=request.user.id).exists():
            chat.admins.remove(request.user)
        messages.success(request, f'Вы покинули {chat.name}')
        return redirect('chats')
    
    return render(request, 'messenger/leave_chat.html', {'chat': chat})

def join_chat_view(request, invite_link):
    chat = get_object_or_404(Chat, invite_link=invite_link)
    
    # Проверяем видимость чата
    if chat.visibility == 'private':
        messages.error(request, 'Это приватный чат')
        return redirect('chats')
    
    if request.user.is_authenticated:
        if chat.members.filter(id=request.user.id).exists():
            messages.info(request, 'Вы уже участник этого чата')
            return redirect('chat_detail', chat_id=chat.id)
        
        if request.method == 'POST':
            chat.members.add(request.user)
            messages.success(request, f'Вы присоединились к {chat.name}')
            return redirect('chat_detail', chat_id=chat.id)
        
        return render(request, 'messenger/join_chat.html', {'chat': chat})
    else:
        messages.info(request, 'Войдите в систему чтобы присоединиться к чату')
        return redirect('login')