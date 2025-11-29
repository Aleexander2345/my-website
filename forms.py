from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.core.validators import RegexValidator
from .models import CustomUser, Message, Chat

class PhoneRegistrationForm(forms.ModelForm):
    phone_number = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '+7 (999) 123-45-67',
            'pattern': '^\\+[1-9]\\d{1,14}$'
        }),
        validators=[
            RegexValidator(
                regex='^\\+[1-9]\\d{1,14}$',
                message='Введите номер в международном формате: +79991234567'
            )
        ]
    )
    
    class Meta:
        model = CustomUser
        fields = ['phone_number']

class VerificationForm(forms.Form):
    verification_code = forms.CharField(
        max_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '000000',
            'maxlength': '6'
        })
    )

class AvatarSelectionForm(forms.Form):
    avatar_choice = forms.ChoiceField(
        choices=CustomUser.AVATAR_CHOICES,
        widget=forms.RadioSelect(attrs={'class': 'avatar-radio'}),
        label="Выберите стиль аватара"
    )

class UserSearchForm(forms.Form):
    search_query = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Введите номер телефона, username или ID'
        })
    )

class MessageForm(forms.ModelForm):
    file = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={
            'class': 'file-input',
            'accept': '*/*',
            'style': 'display: none;'
        })
    )
    
    class Meta:
        model = Message
        fields = ['text', 'file']
        widgets = {
            'text': forms.TextInput(attrs={
                'class': 'form-control message-input',
                'placeholder': 'Введите сообщение...',
                'autocomplete': 'off'
            })
        }

class CustomPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields:
            self.fields[field].widget.attrs.update({'class': 'form-control'})

class ProfileSettingsForm(forms.ModelForm):
    avatar = forms.ImageField(
        required=False,
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': 'image/*'
        })
    )
    
    class Meta:
        model = CustomUser
        fields = ['avatar', 'avatar_choice', 'username_display', 'bio', 'hide_phone_number', 'allow_file_sharing', 'theme']
        widgets = {
            'username_display': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'username'
            }),
            'bio': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Расскажите о себе...'
            }),
            'hide_phone_number': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            'allow_file_sharing': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            'theme': forms.Select(attrs={
                'class': 'form-control'
            }),
            'avatar_choice': forms.Select(attrs={
                'class': 'form-control'
            }),
        }

class CreateGroupForm(forms.ModelForm):
    members = forms.ModelMultipleChoiceField(
        queryset=CustomUser.objects.none(),
        required=False,
        widget=forms.SelectMultiple(attrs={
            'class': 'form-control',
            'style': 'height: 150px;'
        }),
        label="Добавить участников"
    )
    
    class Meta:
        model = Chat
        fields = ['name', 'description', 'visibility']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Название группы'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Описание группы (необязательно)',
                'rows': 3
            }),
            'visibility': forms.Select(attrs={
                'class': 'form-control'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if self.user:
            # Исключаем текущего пользователя и ботов из списка участников
            self.fields['members'].queryset = CustomUser.objects.exclude(
                id=self.user.id
            ).exclude(is_bot=True)

class CreateChannelForm(forms.ModelForm):
    avatar = forms.ImageField(
        required=True,
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': 'image/*'
        }),
        label="Аватар канала*"
    )
    
    class Meta:
        model = Chat
        fields = ['name', 'description', 'avatar', 'visibility', 'is_broadcast']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Название канала'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Описание канала',
                'rows': 3
            }),
            'visibility': forms.Select(attrs={
                'class': 'form-control'
            }),
            'is_broadcast': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

class AddAdminForm(forms.Form):
    user = forms.ModelChoiceField(
        queryset=CustomUser.objects.none(),
        widget=forms.Select(attrs={
            'class': 'form-control'
        }),
        label="Пользователь"
    )
    
    def __init__(self, *args, **kwargs):
        self.chat = kwargs.pop('chat', None)
        super().__init__(*args, **kwargs)
        if self.chat:
            # Исключаем текущих админов и создателя
            current_admins = self.chat.admins.all()
            creator = self.chat.created_by
            excluded_users = list(current_admins) + [creator]
            self.fields['user'].queryset = CustomUser.objects.exclude(
                id__in=[user.id for user in excluded_users]
            ).exclude(is_bot=True)

class TransferOwnershipForm(forms.Form):
    new_owner = forms.ModelChoiceField(
        queryset=CustomUser.objects.none(),
        widget=forms.Select(attrs={
            'class': 'form-control'
        }),
        label="Новый создатель"
    )
    
    def __init__(self, *args, **kwargs):
        self.chat = kwargs.pop('chat', None)
        super().__init__(*args, **kwargs)
        if self.chat:
            # Только участники чата могут стать создателями
            self.fields['new_owner'].queryset = self.chat.members.exclude(
                id=self.chat.created_by.id
            ).exclude(is_bot=True)