import json
from pathlib import Path
from urllib.parse import urlencode

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import get_language

register = template.Library()


@register.simple_tag
def asset(path: str) -> str:
    """
    The static URL with the file's modification time as version, so the
    browser fetches a changed file instead of using its cached copy. On the
    server the name itself has a hash of the contents: a version on top would
    make browsers fetch every file again after each deploy.
    """
    url = static(path)
    if url != f"{settings.STATIC_URL}{path}":
        return url
    found = finders.find(path)
    if not found:
        return url
    return f"{url}?v={int(Path(str(found)).stat().st_mtime)}"


@register.simple_tag
def module_preloads(directory: str) -> SafeString:
    """
    Load the JavaScript modules in a static directory at once, instead of
    each after the one that imports it. The import map points the imports
    at the versioned URLs (see `asset`), which the browser can keep. Goes
    before the page's first module script.
    """
    found = finders.find(directory)
    if not found:
        raise ValueError(f"no static directory {directory}")
    names = [
        f"{directory}/{path.name}"
        for path in sorted(Path(str(found)).glob("*.js"))
    ]
    imports = {f"{settings.STATIC_URL}{name}": asset(name) for name in names}
    return format_html(
        '<script type="importmap">{}</script>{}',
        # Only our own file names: nothing in it needs escaping.
        mark_safe(json.dumps({"imports": imports})),
        format_html_join(
            "",
            '\n  <link rel="modulepreload" href="{}">',
            ((url,) for url in imports.values()),
        ),
    )


@register.simple_tag
def javascript_catalog() -> str:
    """
    The URL of the JavaScript translations, with the language and the
    compiled translations' modification time in it: the catalog is cached
    for a year, so a language switch or new translations need a new URL.
    """
    compiled = [
        path.stat().st_mtime
        for locale in settings.LOCALE_PATHS
        for path in Path(locale).glob("*/LC_MESSAGES/djangojs.mo")
    ]
    query = urlencode(
        {"lang": get_language(), "v": int(max(compiled, default=0))}
    )
    return f"{reverse('javascript-catalog')}?{query}"


@register.simple_block_tag
def page_title(content: str) -> SafeString:
    """
    The page's title, for the browser and for the preview of a shared link.
    A template block can only be used once, so this writes both.
    """
    return format_html(
        '<title>{0}</title>\n  <meta property="og:title" content="{0}">',
        content,
    )
