"""字体渲染偏好与「自动」判定逻辑的回归测试。

背景：ClearType 次像素抗锯齿会在笔画边缘留彩边，高缩放屏上改用灰度。
字体引擎必须在 QApplication 之前决定，所以偏好读取与判定都是纯函数，
这里不依赖真实窗口。
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

from lifetrack import app as app_module
from lifetrack.services.preferences import (
    FONT_RENDER_AUTO,
    FONT_RENDER_GRAY,
    FONT_RENDER_SYSTEM,
)

from .base import ServiceTestCase


class FontRenderPreferenceTest(ServiceTestCase):
    def test_default_is_auto(self) -> None:
        self.assertEqual(self.svc.preferences.font_render, FONT_RENDER_AUTO)

    def test_set_each_choice(self) -> None:
        for value in (FONT_RENDER_GRAY, FONT_RENDER_SYSTEM, FONT_RENDER_AUTO):
            self.svc.preferences.font_render = value
            self.assertEqual(self.svc.preferences.font_render, value)

    def test_invalid_value_falls_back_to_auto(self) -> None:
        self.svc.preferences.font_render = "bogus"
        self.assertEqual(self.svc.preferences.font_render, FONT_RENDER_AUTO)


class GrayscaleDecisionTest(unittest.TestCase):
    def test_forced_gray_always_true(self) -> None:
        with mock.patch.object(app_module, "_system_scale", return_value=1.0):
            self.assertTrue(app_module._prefer_grayscale(FONT_RENDER_GRAY))

    def test_forced_system_always_false(self) -> None:
        with mock.patch.object(app_module, "_system_scale", return_value=2.0):
            self.assertFalse(app_module._prefer_grayscale(FONT_RENDER_SYSTEM))

    def test_auto_follows_system_scale(self) -> None:
        cases = ((1.0, False), (1.25, True), (1.5, True), (2.0, True))
        for scale, expected in cases:
            with mock.patch.object(app_module, "_system_scale", return_value=scale):
                self.assertEqual(
                    app_module._prefer_grayscale(FONT_RENDER_AUTO),
                    expected,
                    f"scale={scale}",
                )


class FontEngineSelectionTest(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("QT_QPA_PLATFORM", None)

    def test_grayscale_requests_freetype_engine(self) -> None:
        os.environ.pop("QT_QPA_PLATFORM", None)
        with mock.patch.object(app_module.sys, "platform", "win32"):
            app_module._select_font_engine(True)
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "windows:fontengine=freetype")

    def test_grayscale_keeps_existing_windows_platform(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "windows"
        with mock.patch.object(app_module.sys, "platform", "win32"):
            app_module._select_font_engine(True)
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "windows:fontengine=freetype")

    def test_grayscale_does_not_touch_offscreen_platform(self) -> None:
        # 测试/截图跑 offscreen 时不能改平台，否则起不来
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        with mock.patch.object(app_module.sys, "platform", "win32"):
            app_module._select_font_engine(True)
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "offscreen")

    def test_system_render_leaves_platform_alone(self) -> None:
        os.environ.pop("QT_QPA_PLATFORM", None)
        with mock.patch.object(app_module.sys, "platform", "win32"):
            app_module._select_font_engine(False)
        self.assertNotIn("QT_QPA_PLATFORM", os.environ)
