from typing import Any

from django.core.management.commands import makemessages


class Command(makemessages.Command):
    """
    Django's makemessages, which also collects the JavaScript's own helpers:
    t("text") and tn(count, "one", "other") (see static/chartist/app.js).

    Third-party files in static/chartist/vendor/ are skipped.
    """

    JAVASCRIPT_KEYWORDS = ["--keyword=t", "--keyword=tn:2,3"]

    def handle(self, *args: Any, **options: Any) -> None:
        options["ignore_patterns"] = [
            *options.get("ignore_patterns", []),
            "analyzer/static/chartist/vendor/*",
        ]
        if options.get("domain") == "djangojs":
            self.xgettext_options = [
                *makemessages.Command.xgettext_options,
                *self.JAVASCRIPT_KEYWORDS,
            ]
        super().handle(*args, **options)
