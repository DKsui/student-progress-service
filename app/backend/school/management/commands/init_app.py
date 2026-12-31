"""Reference subjects only: no people, classes, assignments or sample content."""
from django.core.management.base import BaseCommand
from django.db import transaction
from school.catalog import SUBJECTS
from school.models import Subject


class Command(BaseCommand):
    help = 'Подготовить справочник предметов. Не создавать демонстрационные данные.'

    @transaction.atomic
    def handle(self, *args, **options):
        for sid, name, symbol in SUBJECTS:
            Subject.objects.get_or_create(id=sid, defaults={'name': name, 'symbol': symbol})
        self.stdout.write('Справочник предметов готов. Существующие данные сохранены.')
