import shutil
import tempfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Account
from store.banner_rotation import (
    current_batch,
    get_active_banners,
    get_settings,
    next_rotation_date,
)
from store.models import HomeBanner

TEMP_MEDIA = tempfile.mkdtemp(prefix='banner-rotation-tests-')


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class BannerRotationTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        settings = get_settings()
        settings.anchor_date = date(2026, 11, 30)
        settings.days_per_batch = 7
        settings.rotation_enabled = True
        settings.batch_override = None
        settings.save()

    def _make_banner(self, batch, slide, active=True):
        return HomeBanner.objects.create(
            batch=batch,
            slide_number=slide,
            title_main=f'Banner {batch}-{slide}',
            title_highlight='Highlight',
            description='Description',
            button_text='Shop now',
            button_link='/store/',
            is_active=active,
            background_image=SimpleUploadedFile(
                f'banner-{batch}-{slide}.jpg', b'fake-image-bytes', content_type='image/jpeg',
            ),
        )

    def _seed_four_sets(self):
        for batch in range(1, 5):
            for slide in range(1, 4):
                self._make_banner(batch, slide)

    def test_weekly_rotation_wraps_back_to_first_set(self):
        self._seed_four_sets()
        self.assertEqual(current_batch(date(2026, 11, 30)), 1)
        self.assertEqual(current_batch(date(2026, 12, 6)), 1)
        self.assertEqual(current_batch(date(2026, 12, 7)), 2)
        self.assertEqual(current_batch(date(2026, 12, 14)), 3)
        self.assertEqual(current_batch(date(2026, 12, 21)), 4)
        self.assertEqual(current_batch(date(2026, 12, 28)), 1)
        self.assertEqual(current_batch(date(2026, 11, 1)), 1)  # before anchor

    def test_next_rotation_date(self):
        self._seed_four_sets()
        self.assertEqual(next_rotation_date(date(2026, 11, 30)), date(2026, 12, 7))
        self.assertEqual(next_rotation_date(date(2026, 12, 7)), date(2026, 12, 14))

    def test_override_and_paused_rotation(self):
        self._seed_four_sets()
        settings = get_settings()
        settings.batch_override = 3
        settings.save()
        self.assertEqual(current_batch(date(2026, 12, 28)), 3)
        self.assertIsNone(next_rotation_date(date(2026, 12, 28)))

        settings.batch_override = None
        settings.rotation_enabled = False
        settings.save()
        self.assertEqual(current_batch(date(2026, 12, 28)), 1)
        self.assertIsNone(next_rotation_date(date(2026, 12, 28)))

    def test_only_live_set_is_returned(self):
        self._seed_four_sets()
        banners, batch = get_active_banners(date(2026, 12, 7))
        self.assertEqual(batch, 2)
        self.assertEqual(set(banners), {1, 2, 3})
        self.assertTrue(all(b.batch == 2 for b in banners.values()))

    def test_inactive_banner_skipped_and_empty_set_falls_back(self):
        self._seed_four_sets()
        HomeBanner.objects.filter(batch=2, slide_number=1).update(is_active=False)
        banners, batch = get_active_banners(date(2026, 12, 7))
        self.assertEqual(batch, 2)
        self.assertEqual(set(banners), {2, 3})

        HomeBanner.objects.filter(batch=2).update(is_active=False)
        banners, batch = get_active_banners(date(2026, 12, 7))
        self.assertEqual(batch, 1)
        self.assertEqual(set(banners), {1, 2, 3})

    def test_home_view_renders_only_current_set(self):
        self._seed_four_sets()
        settings = get_settings()
        settings.batch_override = 2
        settings.save()

        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['banner_batch'], 2)
        self.assertEqual(set(response.context['banners']), {1, 2, 3})
        self.assertContains(response, 'Banner 2-1')
        self.assertNotContains(response, 'data-slide="4"')
        self.assertNotContains(response, 'floating-card')
        self.assertNotContains(response, 'AI-Powered')
        self.assertNotContains(response, '99.9%')
        self.assertNotContains(response, '+500%')

    def test_get_started_is_visible_to_guests_and_signed_in_users(self):
        guest_page = self.client.get(reverse('home'))
        self.assertContains(guest_page, 'Get Started')
        self.assertContains(guest_page, reverse('register'))

        user = Account.objects.create_user(
            first_name='Kwame',
            last_name='Mensah',
            username='kwame',
            email='kwame@example.com',
            password='testpass123',
        )
        self.client.force_login(user)
        signed_in_page = self.client.get(reverse('home'))
        self.assertContains(signed_in_page, 'Get Started')
        self.assertContains(signed_in_page, reverse('store'))

    def test_home_view_falls_back_to_default_slides_without_banners(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The right laptop for the work you do')
        self.assertContains(response, 'data-slide="4"')

    def test_admin_pages_render(self):
        Account.objects.create_superuser(
            email='admin@example.com',
            username='admin',
            password='testpass123',
        )
        self.client.force_login(Account.objects.get(username='admin'))
        self._seed_four_sets()

        changelist = self.client.get(reverse('admin:store_homebanner_changelist'))
        self.assertEqual(changelist.status_code, 200)
        self.assertContains(changelist, 'Live now')

        change_page = self.client.get(reverse('admin:store_homebanner_change', args=[1]))
        self.assertEqual(change_page.status_code, 200)

        settings_page = self.client.get(
            reverse('admin:store_bannerrotationsettings_changelist')
        )
        self.assertEqual(settings_page.status_code, 200)

    def test_seeder_creates_twelve_banners_and_is_idempotent(self):
        call_command('seed_home_banners', verbosity=0)
        self.assertEqual(HomeBanner.objects.count(), 12)
        self.assertEqual(
            set(HomeBanner.objects.values_list('batch', flat=True)), {1, 2, 3, 4},
        )
        self.assertEqual(current_batch(), 1)

        call_command('seed_home_banners', verbosity=0)
        self.assertEqual(HomeBanner.objects.count(), 12)

        call_command('seed_home_banners', '--force', verbosity=0)
        self.assertEqual(HomeBanner.objects.count(), 12)
        self.assertTrue(all(b.background_image for b in HomeBanner.objects.all()))
