"""主题切换：偏好存取、配色写入与 QSS 一致性。"""
import unittest

from lifetrack.services.preferences import THEME_CHOICES, THEME_CLASSIC, THEME_DEFAULT, THEME_LIGHT
from lifetrack.ui import theme

from .base import ServiceTestCase


class ThemePreferenceTest(ServiceTestCase):
    def test_default_is_classic(self):
        self.assertEqual(self.svc.preferences.ui_theme, THEME_DEFAULT)
        self.assertEqual(THEME_DEFAULT, THEME_CLASSIC)

    def test_set_and_roundtrip(self):
        self.svc.preferences.ui_theme = THEME_LIGHT
        self.assertEqual(self.svc.preferences.ui_theme, THEME_LIGHT)
        self.svc.preferences.ui_theme = THEME_CLASSIC
        self.assertEqual(self.svc.preferences.ui_theme, THEME_CLASSIC)

    def test_invalid_falls_back_to_default(self):
        self.svc.preferences.ui_theme = "neon"
        self.assertEqual(self.svc.preferences.ui_theme, THEME_DEFAULT)
        self.assertIn(THEME_DEFAULT, THEME_CHOICES)


class ThemePaletteTest(unittest.TestCase):
    def tearDown(self):
        theme.set_theme(THEME_DEFAULT)

    def test_set_theme_updates_palette_and_qss(self):
        theme.set_theme(THEME_LIGHT)
        self.assertEqual(theme.SIDEBAR_BG, "#FFFFFF")
        self.assertIn("#EAF1FF", theme.qss())

        theme.set_theme(THEME_CLASSIC)
        self.assertEqual(theme.SIDEBAR_BG, "#141E33")
        qss = theme.qss()
        self.assertIn("#141E33", qss)
        self.assertIn("#4B7BF0", qss)

    def test_invalid_theme_falls_back(self):
        theme.set_theme("neon")
        self.assertEqual(theme.active_theme(), THEME_DEFAULT)

    def test_acceptance_selectors_survive_any_theme(self):
        for name in THEME_CHOICES:
            theme.set_theme(name)
            qss = theme.qss()
            self.assertIn('[kbFocus="true"]:focus', qss)
            self.assertIn("QTableWidget::item:hover", qss)


if __name__ == "__main__":
    unittest.main()
