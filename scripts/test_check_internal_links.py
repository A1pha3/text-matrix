"""Regression tests for minified HTML, fragment references and subpath builds."""
import tempfile
import unittest
from pathlib import Path

from check_internal_links import LinkChecker, fragment_targets


class InternalLinksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(fragment_targets.cache_clear)
        self.root = Path(tmp.name)
        self.page = self.root / 'tags/c#/index.html'
        self.page.parent.mkdir(parents=True)
        self.page.write_text('<h2 id=语言>标题</h2><a name="legacy"></a><p data-id=wrong>')
        (self.root / 'index.html').write_text("<main id='目录'></main>")
        self.checker = LinkChecker(self.root, 'https://example.org/mirror/')

    def check_links(self, links):
        with self.page.open('a') as page:
            for link in links:
                page.write(f'<a href="{link}">link</a>')
        self.checker.check_html(self.page)
        return set(self.checker.broken)

    def test_valid_targets(self):
        self.assertEqual(self.check_links([
            '#语言', '?p=2#legacy', '../../#目录', '/mirror/tags/c%23/#%E8%AF%AD%E8%A8%80',
            'https://example.org/mirror/#目录:~:text=some', '#top', '#:~:text=example',
            'https://other.example.org/#missing', '#',
        ]), set())
        self.assertEqual(self.checker.fragments, 6)

    def test_missing_and_outside_mirror(self):
        self.assertEqual(self.check_links([
            '#wrong', '#missing', '../../#missing', '/mirror/missing/', '/tags/c%23/',
        ]), {'/tags/c%23/index.html#wrong', '/tags/c%23/index.html#missing',
             '/#missing', '/missing/', '/tags/c%23/'})
