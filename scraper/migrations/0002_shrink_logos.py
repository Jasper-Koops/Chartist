from django.apps.registry import Apps
from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor

from scraper.logos import shrink_logo


def shrink_logos(
    apps: Apps, schema_editor: BaseDatabaseSchemaEditor | None
) -> None:
    """
    Shrink the logos stored before the import did so: it only downloads a
    logo again when it changes.
    """
    PartyLogo = apps.get_model("scraper", "PartyLogo")
    for logo in PartyLogo.objects.all():
        logo.image, logo.content_type = shrink_logo(
            bytes(logo.image), logo.content_type
        )
        logo.save(update_fields=["image", "content_type"])


class Migration(migrations.Migration):
    dependencies = [("scraper", "0001_initial")]

    # Going back keeps the small logos, which work just as well.
    operations = [migrations.RunPython(shrink_logos, migrations.RunPython.noop)]
