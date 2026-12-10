import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import locmatch  # noqa: E402


class LocmatchTests(unittest.TestCase):
    def test_xpath_two_attrs(self):
        p = locmatch.parse_simple({"by": "xpath", "value": "//input[@placeholder='User ID' and @name='a']"})
        self.assertEqual(p, {"scope": None, "tag": "input", "attrs": {"placeholder": "User ID", "name": "a"}})

    def test_xpath_scoped_form(self):
        p = locmatch.parse_simple({"by": "xpath", "value": "//form[@name='loginForm']//input[@name='Account_ID']"})
        self.assertEqual(p["scope"], {"tag": "form", "attrs": {"name": "loginForm"}})
        self.assertEqual(p["tag"], "input")
        self.assertEqual(p["attrs"], {"name": "Account_ID"})

    def test_css_id(self):
        p = locmatch.parse_simple({"by": "css", "value": "input#user"})
        self.assertEqual(p, {"scope": None, "tag": "input", "attrs": {"id": "user"}})
        p = locmatch.parse_simple({"by": "css", "value": "button[type='submit']"})
        self.assertEqual(p["attrs"], {"type": "submit"})
        p = locmatch.parse_simple({"by": "css", "value": "tr.row"})
        self.assertEqual(p["attrs"], {"class": "row"})

    def test_id_and_name(self):
        self.assertEqual(locmatch.parse_simple({"by": "id", "value": "x"})["attrs"], {"id": "x"})
        self.assertEqual(locmatch.parse_simple({"by": "name", "value": "y"})["attrs"], {"name": "y"})

    def test_abs_xpath_returns_none(self):
        self.assertIsNone(locmatch.parse_simple({"by": "xpath", "value": "/html/body/form/input"}))
        self.assertIsNone(locmatch.parse_simple({"by": "text", "value": "Sign in"}))
        self.assertIsNone(locmatch.parse_simple({"by": "css", "value": "div > span"}))

    def test_matches_requires_all_attrs(self):
        p = locmatch.parse_simple({"by": "xpath", "value": "//input[@placeholder='User ID' and @name='a']"})
        self.assertTrue(locmatch.matches("input", {"placeholder": "User ID", "name": "a", "x": "1"}, p))
        self.assertFalse(locmatch.matches("input", {"placeholder": "User ID"}, p))
        self.assertFalse(locmatch.matches("div", {"placeholder": "User ID", "name": "a"}, p))

    def test_matches_class_token(self):
        p = locmatch.parse_simple({"by": "css", "value": "tr.row"})
        self.assertTrue(locmatch.matches("tr", {"class": "a row b"}, p))
        self.assertFalse(locmatch.matches("tr", {"class": "rows"}, p))


if __name__ == "__main__":
    unittest.main()
