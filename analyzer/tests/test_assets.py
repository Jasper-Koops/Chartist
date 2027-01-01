import json
import re

from django.test import SimpleTestCase

from analyzer.templatetags.assets import asset, module_preloads


class TestModulePreloads(SimpleTestCase):
    def test_imports_and_preloads_use_the_versioned_urls(self) -> None:
        html = module_preloads("chartist/home")
        found = re.search(r'<script type="importmap">(.*?)</script>', html)
        assert found is not None
        imports = json.loads(found[1])["imports"]
        self.assertEqual(
            asset("chartist/home/map.js"),
            imports["/static/chartist/home/map.js"],
        )
        self.assertEqual(
            list(imports.values()),
            re.findall(r'<link rel="modulepreload" href="(.*?)">', html),
        )

    def test_unknown_directory_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            module_preloads("chartist/missing")
