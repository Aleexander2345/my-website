from django import forms
from .models import Bot

class BotCreationForm(forms.ModelForm):
    class Meta:
        model = Bot
        fields = ['name', 'username', 'description', 'bot_type', 'webhook_url']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Название бота'
            }),
            'username': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'username_bot'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Описание бота',
                'rows': 3
            }),
            'bot_type': forms.Select(attrs={
                'class': 'form-control'
            }),
            'webhook_url': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://example.com/webhook'
            }),
        }