# Home page banner rotation

The home hero shows **3 banners at a time**. Twelve banners are grouped into
**4 weekly sets**; each set stays live for 7 days, then the next set takes over.
After set 4, the cycle returns to set 1 automatically. No cron job or background
worker is needed — the live set is calculated from the calendar on each request.

## Seed the banners

```bash
python3 manage.py seed_home_banners
```

In Docker:

```bash
docker compose exec web python manage.py seed_home_banners
```

The command is idempotent: running it again leaves admin edits untouched.
Use `--force` to reset copy and images to the seeded defaults, or `--clear`
to delete all banners first.

The images live in `static/images/banners/rotation/` and are copied into
`media/photos/banners/` when seeded. See that folder's `CREDITS.md`
for the Unsplash License and source URLs.

## How the rotation is calculated

`store/banner_rotation.py` computes:

```
weeks_elapsed = (today - anchor_date).days // days_per_batch
live_set = (weeks_elapsed % number_of_sets) + 1
```

Defaults: `anchor_date = 2026-11-30` (a Monday, set 1), `days_per_batch = 7`.
With today's 12 banners that means:

| Week beginning | Live set |
| --- | --- |
| 30 Nov 2026 | 1 — Laptops, repairs & upgrades |
| 7 Dec 2026 | 2 — Business IT |
| 14 Dec 2026 | 3 — Workstations & gaming |
| 21 Dec 2026 | 4 — Business infrastructure |
| 28 Dec 2026 | 1 — again |

If a scheduled set has no active banners, the first set that does have active
banners is shown instead, so the hero is never empty.

## Admin controls

- **`/securelogin/store/homebanner/`** — all 12 banners. The *Live now* column
  shows which ones are currently on the home page. Filter by *Set*, toggle
  *active* inline, and edit text/images as usual.
- Admin actions: **Make this set live now** (forces a set and pauses rotation)
  and **Resume automatic weekly rotation**.
- **`/securelogin/store/bannerrotationsettings/`** — adjust the anchor date,
  change the number of days per set, pause rotation, or force a set manually.

To add a fifth set, create three banners with `batch = 5` and slides 1–3 in
admin; the cycle length grows automatically.

## Tests

```bash
python3 manage.py test store.tests_banner_rotation
```
