# Kamerkaart

Kamerkaart (code name: Chartist) is a tool designed to analyze and visualize voting patterns of political parties based on their voting records.

## Features
- Import motions, votes and motion texts from the API of the Dutch House of Representatives (Tweede Kamer), kept in sync on every run
- Detect parties that continue under a new name (e.g. GroenLinks-PvdA -> PRO); the successor inherits the votes in the analysis
- Run PCA (Principal Component Analysis) on voting data to identify patterns among political parties
- Calculate a pairwise agreement matrix between parties, overall and per month
- Provide an API to access processed data for frontend visualization
- Test pages for the charts, parties and motions


## Installation

Use Python 3.11 or newer. The commands below use Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate

# Install dependencies (use requirements/base.txt for production)
pip install -r requirements/dev.txt

# Create the local settings file, then set SECRET_KEY (and DATABASES,
# ALLOWED_HOSTS, DEBUG as needed). Settings refuse to load without it.
cp Chartist/secrets/secrets.example.py Chartist/secrets/local.py

# Generate a value to paste into SECRET_KEY in the local settings file
python -c "from secrets import token_urlsafe; print(token_urlsafe(64))"

# Run migrations
python manage.py migrate

# Load initial data (parties, motions, votes and motion texts)
python manage.py import_data

# Run initial analysis (participation, PCA and agreement matrix)
python manage.py run_analysis

# Create a superuser for admin access
python manage.py createsuperuser
```

## Starting the server:

```bash
python manage.py runserver
```

## Keeping the data up to date

Run the import and the analysis by hand:

```bash
# Sync parties, votes and texts with the API. Every run is recorded as an
# ImportRun (visible in the admin and in /api/v1/status/).
python manage.py import_data

# Re-download every motion text, e.g. after changing the text extraction.
python manage.py import_data --refetch-texts

python manage.py run_analysis
```

Or both in one go, as the nightly schedule does (the analysis is skipped when
the import fails):

```bash
python manage.py nightly_update
```

Run that from cron or a scheduled job at the time in `NIGHTLY_UPDATE_CRON`
(`Chartist/settings.py`, 04:00), or let Celery start it at that time. This
needs a Redis server on `127.0.0.1:6379` (see `CELERY_BROKER_URL` in
`Chartist/settings.py`; on Ubuntu: `sudo apt install redis-server`) and two
processes next to the Django server:

```bash
# Worker: executes the tasks
celery -A Chartist worker --loglevel=info

# Scheduler: starts the nightly task
celery -A Chartist beat --loglevel=info
```

Motion texts are downloaded when missing or when their publication identifier,
document version, or version modification timestamp changes.
A failed download keeps the previous text and is retried on the next import.

## Deployment

The site runs on DigitalOcean App Platform from the `Dockerfile`, with a
PostgreSQL development database. Without `Chartist/secrets/local.py` the
settings come from environment variables: `SECRET_KEY` and `DATABASE_URL`
(required), `ALLOWED_HOSTS` (comma-separated), `SENTRY_DSN` and
`SITE_PASSWORD` (while set, visitors need this password; any user name).

1. Open <https://cloud.digitalocean.com/apps/new?repo=https://github.com/Jasper-Koops/Chartist/tree/main>.
   It reads `.do/deploy.template.yaml`. Fill in the secrets and check the price
   before creating the app.
2. Add the nightly job: paste `.do/nightly-job.yaml` into the app spec
   (Settings > App Spec > Edit). The site is empty until this job has run;
   the file explains how to run it right away.

The container updates the database tables when it starts. PostgreSQL enforces
the `max_length` of a field and SQLite does not, so run the tests against
PostgreSQL after changing a model.

The API is public, so the server limits what it costs (`api/limits.py`,
`api/caching.py`): at most 500 results per page, answers are kept for 5
minutes, and each visitor gets 120 requests a minute (more gives a 429).
Change that last one with the environment variable `API_RATE_LIMIT`, e.g.
`300/min`; empty turns it off. On a development machine the cache and the rate
limit are off.

## Error reports (Sentry)

Set `SENTRY_DSN` in `Chartist/secrets/local.py` to send errors to Sentry
(project `chartist`); without it nothing is sent, and nothing is sent while
the tests run. Reports are marked `development` when `DEBUG` is on, else
`production`. Sentry also receives performance traces (every request in
development, one in ten in production) and the app's logs at INFO and above.
Visitor details (IP addresses, cookies, request bodies) are kept out.

The nightly update reports to Sentry as the cron monitor
`chartist-nightly-update`. Sentry creates the monitor on the first run and
raises an alert when a run fails, takes over 35 minutes, or does not start
within 30 minutes of its scheduled time.

## Party successions and aliases

Successions (a party continuing under a new identity) are detected during the
import. Check or correct them in the admin under *Party successions*; a
detection is never deleted automatically, so a correction is kept.

Aliases are older API ids under which the API still records a party's votes
(e.g. 50PLUS after it was registered again in 2025). They are detected during
the import too, and listed in the admin under *Party aliases*.

## Important urls
- API Root (Interactive): `http://127.0.0.1:8000/api/v1/`
- Data status (last sync, newest vote): `http://127.0.0.1:8000/api/v1/status/`
- Admin Panel: `http://127.0.0.1:8000/project-admin/`
- Home (landscape, agreement matrix, parties, axes): `http://127.0.0.1:8000/`
- Party page (agreement with every party, timeline): `http://127.0.0.1:8000/party/<id>/`
- Pair view (two parties compared): `http://127.0.0.1:8000/pair/<id>/<other_id>/`
- PCA component (parties and motions behind an axis): `http://127.0.0.1:8000/component/<number>/`
- Motion search: `http://127.0.0.1:8000/motions/`
- Motion page (text, documents, votes): `http://127.0.0.1:8000/motion/<id>/`

## Translations

Texts are written in English in the code; the Dutch translations are in
`locale/nl/LC_MESSAGES/`:

- `django.po`: texts in the templates and the Python code;
- `djangojs.po`: texts in the JavaScript, written as `t("...")` or
  `tn(count, "...", "...")` (see `analyzer/static/chartist/app.js`). A text
  that is only known at runtime, such as an API value, is marked where it is
  written with `gettext_noop("...")`.

After changing texts, collect them, translate the new or changed entries
(entries marked `fuzzy` are ignored until checked), then compile:

```bash
python manage.py makemessages -l nl -d django
python manage.py makemessages -l nl -d djangojs
python manage.py compilemessages -l nl --ignore=.venv
```

The pages load the JavaScript translations from `/jsi18n/`.

## Development

Install the pre-commit hooks once; they run the Django checks and tests,
black, ruff and mypy on every commit:

```bash
pre-commit install
```

Browser regression checks run separately against a temporary test database:

```bash
python -m playwright install chromium
python manage.py test browser_tests.journeys
```

They exercise navigation at phone, tablet and desktop widths, the map controls,
statistics, highlight choices, and the party/comparison/motion/axis journey.
The chart libraries and fonts are served from `analyzer/static/chartist/vendor/`,
so this suite runs without network access. Screenshots are saved in `.browser-artifacts/`.
