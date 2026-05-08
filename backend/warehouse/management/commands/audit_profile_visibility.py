from django.core.management.base import BaseCommand

from warehouse.models import Student


class Command(BaseCommand):
    help = 'Audit profile visibility and verification distribution.'

    def handle(self, *args, **options):
        total = Student.objects.count()
        active_total = Student.objects.filter(is_active=True).count()
        verified_total = Student.objects.filter(is_verified_profile=True).count()
        with_embedding = Student.objects.exclude(profile_embedding=[]).count()

        visibility_counts = {
            key: Student.objects.filter(profile_visibility=key).count()
            for key, _ in Student.ProfileVisibility.choices
        }
        availability_counts = {
            key: Student.objects.filter(availability_status=key).count()
            for key, _ in Student.AvailabilityStatus.choices
        }

        self.stdout.write(f'profiles total={total} active={active_total} verified={verified_total}')
        self.stdout.write(f'profiles with_embedding={with_embedding}')
        for key, count in visibility_counts.items():
            self.stdout.write(f'visibility[{key}]={count}')
        for key, count in availability_counts.items():
            self.stdout.write(f'availability[{key}]={count}')
