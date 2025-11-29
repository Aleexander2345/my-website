import random
from decouple import config
from twilio.rest import Client

class SMSService:
    def __init__(self):
        self.account_sid = config('TWILIO_ACCOUNT_SID', '')
        self.auth_token = config('TWILIO_AUTH_TOKEN', '')
        self.phone_number = config('TWILIO_PHONE_NUMBER', '')
        
    def send_verification_code(self, to_phone_number):
        """Отправка SMS с кодом подтверждения"""
        if not all([self.account_sid, self.auth_token, self.phone_number]):
            # В режиме разработки просто генерируем код без отправки SMS
            code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
            print(f"DEV MODE: Код подтверждения для {to_phone_number}: {code}")
            return code
            
        try:
            client = Client(self.account_sid, self.auth_token)
            code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
            
            message = client.messages.create(
                body=f'Ваш код подтверждения для Global Messenger: {code}',
                from_=self.phone_number,
                to=to_phone_number
            )
            return code
        except Exception as e:
            print(f"Ошибка отправки SMS: {e}")
            return None