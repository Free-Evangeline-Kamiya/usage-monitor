import unittest

from usage_monitor.web.admin_ui import get_admin_html


class AdminUITests(unittest.TestCase):
    def setUp(self):
        self.html = get_admin_html()

    def test_html_document(self):
        self.assertTrue(self.html.lower().startswith("<!doctype html>"))
        self.assertIn('<html lang="ja">', self.html)
        self.assertIn("<body>", self.html)
        self.assertTrue(self.html.endswith("</html>"))

    def test_endpoints(self):
        for path in ("snapshot", "admin/accounts", "admin/accounts/reorder",
                     "admin/tokens", "admin/notification-rules", "costs/summary"):
            with self.subTest(path=path):
                self.assertIn(f"'/api/v1/{path}'", self.html)

    def test_self_contained(self):
        self.assertNotRegex(self.html, r"(?i)<script\b[^>]*\bsrc\s*=|<link\b")

    def test_session_authentication(self):
        self.assertIn("sessionStorage", self.html)
        self.assertIn("Bearer ", self.html)
        self.assertNotIn("localStorage", self.html)
        self.assertNotIn("innerHTML", self.html)
        self.assertNotIn("m.label + ' (' + m.id + ')'", self.html)
