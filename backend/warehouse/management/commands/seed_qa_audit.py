from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections, transaction
from django.utils import timezone

from warehouse.models import (
    Category,
    DeviceAssignment,
    HomeSpotlight,
    Idea,
    IncubationProgram,
    Location,
    NewsCategory,
    NewsItem,
    Notification,
    Product,
    Skill,
    Student,
    StudentApplication,
    StudentRole,
    StudentSkill,
    Supplier,
    Survey,
    SurveyQuestion,
    Team,
    TeamCategory,
    TeamMembership,
)
from warehouse.permissions import ROLE_STUDENT
from warehouse import student_applications as application_service
from warehouse.services import set_balance


QA_ROOT_USERNAME = "qa-root"
QA_ROOT_PASSWORD = "QA-Root-2026!Secure"
QA_STUDENT_EMAIL = "qa.approved@example.com"
QA_STUDENT_CARD = "QA-APPROVED-001"
QA_STUDENT_PASSWORD = "QA-Student-2026!Secure"
QA_PENDING_EMAIL = "qa.pending@example.com"
QA_PENDING_CARD = "QA-PENDING-001"
QA_PENDING_PASSWORD = "QA-Pending-2026!Secure"


class Command(BaseCommand):
    help = (
        "Create deterministic, non-production fixtures for the full functional QA audit. "
        "Resets QA account passwords; runs only with DEBUG=True or --allow-non-debug."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--allow-non-debug",
            action="store_true",
            help="Run even when settings.DEBUG is False (only against a disposable QA database).",
        )

    def handle(self, *args, **options):
        db = connections[DEFAULT_DB_ALIAS].settings_dict
        target = f"NAME={db.get('NAME') or ''} HOST={db.get('HOST') or 'localhost'} PORT={db.get('PORT') or '5432'}"
        if not settings.DEBUG and not options["allow_non_debug"]:
            raise CommandError(
                "seed_qa_audit icra olunmadı: DEBUG=False-dur və bu komanda QA parollarını sıfırlayıb "
                f"test datası yazır (hədəf baza: {target}). Yalnız disposable QA bazası üçün "
                "--allow-non-debug ilə işə salın. / "
                "Refusing to run seed_qa_audit: DEBUG is False and this command resets QA passwords "
                f"and writes fixture data (target database: {target}). Pass --allow-non-debug only "
                "when targeting a disposable QA database."
            )
        self.stdout.write(f"seed_qa_audit target database: {target}")
        with transaction.atomic():
            self._seed()

    def _seed(self):
        root, _ = User.objects.get_or_create(username=QA_ROOT_USERNAME)
        root.email = "qa.root@example.com"
        root.first_name = "QA"
        root.last_name = "Root"
        root.is_staff = True
        root.is_superuser = True
        root.is_active = True
        root.set_password(QA_ROOT_PASSWORD)
        root.save()

        student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        approved_user = self._student_user(
            username="qa-approved",
            email=QA_STUDENT_EMAIL,
            password=QA_STUDENT_PASSWORD,
        )
        pending_user = self._student_user(
            username="qa-pending",
            email=QA_PENDING_EMAIL,
            password=QA_PENDING_PASSWORD,
        )
        approved_user.groups.add(student_group)
        pending_user.groups.add(student_group)

        team_category, _ = TeamCategory.objects.get_or_create(
            name="QA Startup",
            defaults={"description": "Functional audit fixture"},
        )
        team, _ = Team.objects.update_or_create(
            name="QA Orbit Team",
            defaults={
                "startup_names": "Orbit QA",
                "tagline": "Testdən etibara",
                "description": "Portal və operator axınları üçün audit komandası.",
                "industry": "EdTech",
                "development_stage": "Prototype",
                "contact_email": "qa.team@example.com",
                "category": team_category,
                "color_hex": "#315BFF",
                "score_percent": 75,
                "is_active": True,
            },
        )
        approved, _ = Student.objects.update_or_create(
            user=approved_user,
            defaults={
                "full_name": "Ayla Audit",
                "father_name": "Test qızı",
                "student_card_number": QA_STUDENT_CARD,
                "email": QA_STUDENT_EMAIL,
                "phone": "+994501112233",
                "bio": "Deterministik QA tələbə profili.",
                "faculty": "İT və İdarəetmə",
                "group_number": "QA-101",
                "specialty": "İnformasiya texnologiyaları",
                "account_status": Student.AccountStatus.APPROVED,
                "team": team,
                "is_active": True,
            },
        )
        Student.objects.update_or_create(
            user=pending_user,
            defaults={
                "full_name": "Pending Audit",
                "father_name": "Test oğlu",
                "student_card_number": QA_PENDING_CARD,
                "email": QA_PENDING_EMAIL,
                "faculty": "İT və İdarəetmə",
                "group_number": "QA-102",
                "specialty": "Kompüter mühəndisliyi",
                "account_status": Student.AccountStatus.PENDING,
                "is_active": True,
            },
        )

        founder_role, _ = StudentRole.objects.get_or_create(name="Founder")
        TeamMembership.objects.update_or_create(
            student=approved,
            team=team,
            defaults={
                "role": founder_role,
                "responsibilities": "Məhsul və QA koordinasiyası",
                "is_primary": True,
                "is_active": True,
            },
        )
        skill, _ = Skill.objects.get_or_create(name="Product Testing")
        StudentSkill.objects.update_or_create(
            student=approved,
            skill=skill,
            defaults={"level": StudentSkill.Level.ADVANCED},
        )

        product_category, _ = Category.objects.get_or_create(name="QA Cihazları")
        location, _ = Location.objects.get_or_create(name="QA Anbar")
        product, _ = Product.objects.get_or_create(
            sku="QA-LAPTOP-001",
            defaults={
                "name": "QA Test Laptop",
                "description": "Inventory, QR və sorğu axınları üçün cihaz.",
                "category": product_category,
                "unit": "ədəd",
                "price": Decimal("1500.00"),
                "min_stock": Decimal("1.000"),
                "tracking_mode": Product.TrackingMode.DEVICE,
                "is_active": True,
            },
        )
        # stock goes through the service layer (row lock + ADJUST movement), never a raw write
        set_balance(
            product=product,
            location=location,
            new_quantity=Decimal("8.000"),
            user=root,
            note="QA seed balansı",
        )
        DeviceAssignment.objects.get_or_create(
            team=team,
            product=product,
            status=DeviceAssignment.Status.ACTIVE,
            defaults={
                "product_name": product.name,
                "sku": product.sku,
                "location": location,
                "quantity": Decimal("1.000"),
                "note": "QA seed təhvili",
                "created_by": root,
            },
        )

        Idea.objects.get_or_create(
            title="QA Public Idea",
            defaults={
                "description": "Audit kataloqunda görünən təqdim edilmiş ideya.",
                "problem": "Funksional boşluqlar gec görünür.",
                "solution": "Davamlı E2E audit.",
                "target_audience": "Innovation Hub istifadəçiləri",
                "value_proposition": "Sübutlu keyfiyyət xəritəsi",
                "tags": "qa,e2e",
                "team": team,
                "owner": approved,
                "status": Idea.Status.VALIDATION,
                "score": 80,
            },
        )

        now = timezone.now()
        program, _ = IncubationProgram.objects.update_or_create(
            slug="qa-incubation-2026",
            defaults={
                "name": "QA Incubation 2026",
                "summary": "Portal müraciət axınının tam auditi.",
                "description": "Qaralama, fayl, təqdimetmə və geri çəkmə ssenariləri.",
                "eligibility": "Aktiv tələbə hesabı",
                "format": "Hybrid",
                "location": "Innovation Hub",
                "application_deadline": now + timedelta(days=30),
                "start_date": now.date() + timedelta(days=45),
                "end_date": now.date() + timedelta(days=90),
                "status": IncubationProgram.Status.ACTIVE,
                "created_by": root,
            },
        )

        survey, _ = Survey.objects.update_or_create(
            title="QA Portal Sorğusu",
            defaults={
                "description": "Bütün sual tiplərini yoxlayan audit sorğusu.",
                "program": None,
                "status": Survey.Status.ACTIVE,
                "deadline": now + timedelta(days=7),
                "created_by": root,
            },
        )
        questions = [
            ("QA təcrübənizi təsvir edin", SurveyQuestion.QuestionType.TEXTAREA, [], True, 1),
            ("Qiymətləndirmə", SurveyQuestion.QuestionType.RATING, [], True, 2),
            ("Əsas kanal", SurveyQuestion.QuestionType.RADIO, ["Portal", "Email"], True, 3),
            ("İstifadə sayı", SurveyQuestion.QuestionType.NUMBER, [], False, 4),
        ]
        for text, question_type, choices, required, order in questions:
            SurveyQuestion.objects.update_or_create(
                survey=survey,
                question_text=text,
                defaults={
                    "question_type": question_type,
                    "choices_json": choices,
                    "is_required": required,
                    "order": order,
                },
            )

        news_category, _ = NewsCategory.objects.get_or_create(name="QA Xəbərləri")
        self._news_item(
            root,
            news_category,
            title="QA Portal Xəbəri",
            slug="qa-portal-xeberi",
            content_type=NewsItem.ContentType.NEWS,
        )
        self._news_item(
            root,
            news_category,
            title="QA Portal Tədbiri",
            slug="qa-portal-tedbiri",
            content_type=NewsItem.ContentType.EVENT,
            event_date=now + timedelta(days=5),
        )
        self._news_item(
            root,
            news_category,
            title="QA Portal Elanı",
            slug="qa-portal-elani",
            content_type=NewsItem.ContentType.ANNOUNCEMENT,
        )
        application, application_created = StudentApplication.objects.get_or_create(
            student=approved,
            title="QA patent müraciəti",
            defaults={
                "category": StudentApplication.Category.IP_PATENT,
                "description": "Sensor əsaslı ağıllı su sayğacı üçün faydalı model patenti almaq istəyirik.",
                "expected_outcome": "Patent ərizəsinin hazırlanmasında hüquqi və texniki dəstək.",
                "team": team,
                "contact_email": approved.email,
                "contact_phone": approved.phone,
                "status": StudentApplication.Status.SUBMITTED,
                "submitted_at": now,
            },
        )
        if application_created:
            application_service.record_creation(application, actor=approved_user)
        HomeSpotlight.objects.update_or_create(
            title="Innovation Hub QA",
            defaults={
                "summary": "Tam funksional audit mühiti",
                "content": "Public və portal axınlarını eyni deterministik data ilə yoxlayın.",
                "is_active": True,
                "updated_by": root,
            },
        )
        Notification.objects.get_or_create(
            recipient=approved_user,
            title="QA audit bildirişi",
            message="Bildiriş oxuma axını yoxlanmağa hazırdır.",
            defaults={"notification_type": "qa", "level": Notification.Level.INFO},
        )
        Supplier.objects.get_or_create(
            name="QA Təchizatçı",
            defaults={"contact_person": "Audit Operator", "email": "supplier.qa@example.com"},
        )

        self.stdout.write(self.style.SUCCESS("QA audit fixtures are ready."))
        self.stdout.write(f"root={QA_ROOT_USERNAME} password={QA_ROOT_PASSWORD}")
        self.stdout.write(f"approved={QA_STUDENT_EMAIL} password={QA_STUDENT_PASSWORD}")
        self.stdout.write(f"pending={QA_PENDING_EMAIL} password={QA_PENDING_PASSWORD}")
        self.stdout.write(f"program_id={program.id} survey_id={survey.id} product_code={product.inventory_code}")
        self.stdout.write(f"student_application={application.reference} (id={application.id})")

    @staticmethod
    def _student_user(*, username, email, password):
        user, _ = User.objects.get_or_create(username=username)
        user.email = email
        user.first_name = username.split("-")[-1].title()
        user.last_name = "Audit"
        user.is_active = True
        user.is_staff = False
        user.is_superuser = False
        user.set_password(password)
        user.save()
        return user

    @staticmethod
    def _news_item(root, category, *, title, slug, content_type, event_date=None):
        NewsItem.objects.update_or_create(
            slug=slug,
            defaults={
                "title": title,
                "summary": "Funksional audit üçün deterministik public məzmun.",
                "content": "Detail, axtarış və naviqasiya ssenarilərində istifadə olunur.",
                "category": category,
                "content_type": content_type,
                "event_date": event_date,
                "event_location": "Innovation Hub" if event_date else "",
                "event_status": "Planlaşdırılıb" if event_date else "",
                "is_published": True,
                "published_at": timezone.now(),
                "created_by": root,
                "updated_by": root,
            },
        )
