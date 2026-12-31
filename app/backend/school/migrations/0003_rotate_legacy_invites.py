"""Replace short prototype invitations on upgrade; memberships stay intact."""
import secrets
from datetime import timedelta
from django.db import migrations
from django.db.models.functions import Length
from django.utils import timezone


def rotate_legacy_invites(apps, schema_editor):
    Classroom = apps.get_model('school', 'Classroom')
    old_classes = Classroom.objects.annotate(code_length=Length('invite_code')).filter(code_length__lt=32)
    for classroom in old_classes.iterator():
        code = secrets.token_hex(16).upper()
        while Classroom.objects.filter(invite_code=code).exists():
            code = secrets.token_hex(16).upper()
        Classroom.objects.filter(pk=classroom.pk).update(
            invite_code=code, invite_expires_at=timezone.now() + timedelta(days=30))


class Migration(migrations.Migration):
    dependencies = [('school', '0002_release_content_security')]
    operations = [migrations.RunPython(rotate_legacy_invites, reverse_code=migrations.RunPython.noop)]
