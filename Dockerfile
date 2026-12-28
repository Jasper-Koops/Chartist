FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements/base.txt requirements/base.txt
RUN pip install --no-cache-dir -r requirements/base.txt

COPY . .
# Collecting static files needs settings, but not the real key or database.
RUN SECRET_KEY=build DATABASE_URL=sqlite:////tmp/build.sqlite3 \
    python manage.py collectstatic --noinput

RUN useradd --create-home app
USER app

EXPOSE 8080
# Only one container runs, so it can update the database tables as it starts.
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn Chartist.wsgi --bind 0.0.0.0:8080 --workers 2 --threads 4 --preload --worker-tmp-dir /dev/shm --timeout 60"]
