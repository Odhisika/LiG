"""
Seed the home page with 12 rotating hero banners: 4 weekly sets of 3.

Run with:
    python3 manage.py seed_home_banners

Useful options:
    python3 manage.py seed_home_banners --force   # reset copy and images to these defaults
    python3 manage.py seed_home_banners --clear   # delete existing banners first
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from store.banner_rotation import current_batch, get_settings, next_rotation_date
from store.models import HomeBanner

SOURCE_DIR = Path(settings.BASE_DIR) / 'static' / 'images' / 'banners' / 'rotation'

BANNERS = [
    # ── Set 1: Laptops, repairs & upgrades ─────────────────────────────────
    {
        'batch': 1,
        'slide_number': 1,
        'image': 'set1_ai_laptop.jpg',
        'title_main': 'The right laptop for the work you do',
        'title_highlight': 'Configured for you',
        'description': 'Tell us what you need it for. We suggest a machine that fits your budget, install the software you use and have it ready when you collect it.',
        'button_text': 'Browse laptops',
        'button_link': '/hardware/laptops/',
    },
    {
        'batch': 1,
        'slide_number': 2,
        'image': 'set1_repair_service.jpg',
        'title_main': 'Laptop acting up?',
        'title_highlight': 'We diagnose it first',
        'description': 'Screen, battery, keyboard, board or software trouble. We tell you what is wrong and what it will cost before we do any work.',
        'button_text': 'Book a repair',
        'button_link': '/itSolutions/hardwareRepairs/',
    },
    {
        'batch': 1,
        'slide_number': 3,
        'image': 'set1_performance_upgrade.jpg',
        'title_main': 'A quicker PC without the cost of a new one',
        'title_highlight': 'SSD and memory upgrades',
        'description': 'We check the machine, fit a solid-state drive and more memory where it helps, and move your files across. Most upgrades are done the same day.',
        'button_text': 'Ask about an upgrade',
        'button_link': '/itSolutions/hardwareServices/',
    },

    # ── Set 2: Business IT ────────────────────────────────────────────────
    {
        'batch': 2,
        'slide_number': 1,
        'image': 'set2_business_laptop.jpg',
        'title_main': 'Computers for teams of any size',
        'title_highlight': 'Quoted for your setup',
        'description': 'Tell us how many people you are equipping and what they do. We put together a quote with the right mix of machines and accessories.',
        'button_text': 'Request a quote',
        'button_link': '/hardware/desktops/',
    },
    {
        'batch': 2,
        'slide_number': 2,
        'image': 'set2_team_productivity.jpg',
        'title_main': 'Work from anywhere',
        'title_highlight': 'Secure remote access, set up properly',
        'description': 'We connect your team to office systems, email and files, and stay available when something stops working.',
        'button_text': 'See our IT services',
        'button_link': '/itSolutions/networkingSolutions/',
    },
    {
        'batch': 2,
        'slide_number': 3,
        'image': 'set2_security.jpg',
        'title_main': 'Keep an eye on your premises',
        'title_highlight': 'CCTV installed and explained',
        'description': 'Cameras, recording and remote viewing, fitted by our team. We show you how everything works before we leave.',
        'button_text': 'View security options',
        'button_link': '/hardware/security-cameras/',
    },

    # ── Set 3: Workstations & gaming ──────────────────────────────────────
    {
        'batch': 3,
        'slide_number': 1,
        'image': 'set3_creative_studio.jpg',
        'title_main': 'Power for design and editing',
        'title_highlight': 'Workstations chosen for your software',
        'description': 'We match the processor, graphics and memory to the programs you use every day, then test the machine before it leaves us.',
        'button_text': 'Explore workstations',
        'button_link': '/hardware/allproducts/',
    },
    {
        'batch': 3,
        'slide_number': 2,
        'image': 'set3_gaming_setup.jpg',
        'title_main': 'A PC that keeps up with your games',
        'title_highlight': 'Built and tested for you',
        'description': 'Pick a system within your budget. We assemble it, run it through its paces and deliver it to your door.',
        'button_text': 'See gaming systems',
        'button_link': '/hardware/allproducts/',
    },
    {
        'batch': 3,
        'slide_number': 3,
        'image': 'set3_monitor.jpg',
        'title_main': 'Find the right screen for your desk',
        'title_highlight': 'Monitors, keyboards and audio',
        'description': 'Come and see the displays in person. We help you choose the size and resolution that suits the work you do.',
        'button_text': 'Browse monitors',
        'button_link': '/hardware/monitors/',
    },

    # ── Set 4: Business infrastructure ────────────────────────────────────
    {
        'batch': 4,
        'slide_number': 1,
        'image': 'set4_enterprise_office.jpg',
        'title_main': 'Systems that grow with your business',
        'title_highlight': 'Servers, storage and workstations',
        'description': 'We look at what you have now and spec equipment around your workload and budget, without paying for power you will not use.',
        'button_text': 'Talk to our team',
        'button_link': '/itSolutions/hardwareServices/',
    },
    {
        'batch': 4,
        'slide_number': 2,
        'image': 'set4_server_room.jpg',
        'title_main': 'A network that reaches every corner',
        'title_highlight': 'Designed, installed and supported',
        'description': 'From cabling to Wi-Fi coverage, we plan the installation, fit it and keep it running.',
        'button_text': 'Explore networking',
        'button_link': '/hardware/networking/',
    },
    {
        'batch': 4,
        'slide_number': 3,
        'image': 'set4_networking.jpg',
        'title_main': 'Stay working when the power cuts',
        'title_highlight': 'UPS and backup power',
        'description': 'We size a UPS for your router, computers or server, then help you test it so you know it will do its job.',
        'button_text': 'Browse UPS systems',
        'button_link': '/hardware/ups/',
    },
]

TEXT_FIELDS = ('title_main', 'title_highlight', 'description', 'button_text', 'button_link')


class Command(BaseCommand):
    help = 'Seeds 12 copyright-free home banners across 4 auto-rotating weekly sets.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Delete every existing home banner before seeding (use with caution).',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Overwrite copy and images of banners that already exist.',
        )

    def handle(self, *args, **options):
        if options['clear']:
            removed = HomeBanner.objects.count()
            HomeBanner.objects.all().delete()
            self.stdout.write(self.style.WARNING(f'Removed {removed} existing banner(s).'))

        created = updated = unchanged = 0
        for item in BANNERS:
            banner = HomeBanner.objects.filter(
                batch=item['batch'],
                slide_number=item['slide_number'],
            ).first()

            if banner is None:
                banner = HomeBanner(
                    batch=item['batch'],
                    slide_number=item['slide_number'],
                    is_active=True,
                    **{field: item[field] for field in TEXT_FIELDS},
                )
                self._set_image(banner, item['image'])
                banner.save()
                created += 1
            elif options['force']:
                for field in TEXT_FIELDS:
                    setattr(banner, field, item[field])
                banner.is_active = True
                self._set_image(banner, item['image'])
                banner.save()
                updated += 1
            else:
                unchanged += 1

        get_settings()  # create the rotation settings row on first seed
        self.stdout.write(self.style.SUCCESS(
            f'\nHome banners seeded: {created} created, {updated} updated, {unchanged} unchanged.'
        ))
        self.stdout.write(
            f'Live set: {current_batch()} of 4 | Next rotation: {next_rotation_date()}'
        )
        self.stdout.write('Manage them at /securelogin/store/homebanner/')

    def _set_image(self, banner, filename):
        path = SOURCE_DIR / filename
        if not path.exists():
            raise CommandError(f'Missing banner image: {path}')
        if banner.background_image:
            banner.background_image.delete(save=False)
        with path.open('rb') as image_file:
            banner.background_image.save(filename, File(image_file), save=False)
