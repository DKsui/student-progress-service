"""Deliver recovery mail outside HTTP responses; run exactly one queue worker."""
import time
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, close_old_connections
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from school.models import PasswordResetDelivery, User


class Command(BaseCommand):
    help = 'Send queued password reset emails. --loop runs the persistent mail worker.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')

    def handle(self, *args, **options):
        if not settings.PASSWORD_RESET_AVAILABLE:
            if not options['loop']:
                raise CommandError('Configure EMAIL_HOST, DEFAULT_FROM_EMAIL and KONTUR_PUBLIC_URL first.')
            self.stdout.write('Password recovery is not configured; mail worker is idle.')
        try:
            while True:
                close_old_connections()
                if settings.PASSWORD_RESET_AVAILABLE:
                    worked = self.deliver_one()
                else:
                    worked = False
                if not options['loop']:
                    if not worked:
                        break
                elif not worked:
                    time.sleep(5)
        except KeyboardInterrupt:
            return

    def deliver_one(self):
        now = timezone.now()
        with transaction.atomic():
            PasswordResetDelivery.objects.filter(created_at__lt=now - timedelta(days=1)).delete()
            delivery = PasswordResetDelivery.objects.select_for_update().filter(
                processed_at__isnull=True, next_attempt_at__lte=now, attempts__lt=3).order_by('created_at').first()
            if delivery is None:
                return False
            delivery.attempts += 1
            delivery.next_attempt_at = now + timedelta(minutes=5)
            delivery.save(update_fields=['attempts', 'next_attempt_at'])
        users = User.objects.filter(email__iexact=delivery.email, is_active=True)
        if not settings.DEMO_MODE:
            users = users.filter(is_demo=False)
        user = users.first()
        try:
            if user and user.has_usable_password():
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                token = default_token_generator.make_token(user)
                link = f'{settings.PUBLIC_URL}/#reset/{uid}/{token}'
                send_mail('Восстановление пароля в Контуре',
                    'Чтобы задать новый пароль, откройте ссылку в течение часа:\n\n'
                    + link + '\n\nЕсли вы не запрашивали восстановление, просто проигнорируйте это письмо.',
                    settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
            PasswordResetDelivery.objects.filter(pk=delivery.pk).update(processed_at=timezone.now())
        except Exception as error:
            # Never log SMTP content, addresses or reset tokens.
            self.stderr.write(f'Mail delivery {delivery.pk} failed ({type(error).__name__}); attempt {delivery.attempts}/3.')
            if delivery.attempts >= 3:
                PasswordResetDelivery.objects.filter(pk=delivery.pk).update(processed_at=timezone.now())
                self.stderr.write(f'Mail delivery {delivery.pk} exhausted retries; check SMTP configuration.')
        return True
