"""Windows 深色沉浸式标题栏：让系统标题栏与深色侧边栏融为一体。

仅 Windows 生效。优先用 Win11 的 DWMWA_CAPTION_COLOR 把标题栏染成
侧边栏同款深色并设浅色文字；旧系统回退到 DWMWA_USE_IMMERSIVE_DARK_MODE。
其他平台（macOS/Linux）为 no-op。
"""
from __future__ import annotations

import sys

_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_CAPTION_COLOR = 35
_DWMWA_TEXT_COLOR = 36


def _colorref(hex_color: str) -> int:
    """#RRGGBB -> COLORREF（0x00BBGGRR）。"""
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return (b << 16) | (g << 8) | r


def apply_dark_titlebar(window, caption_hex: str, text_hex: str) -> None:
    """把窗口标题栏染成 caption_hex 色、标题文字用 text_hex 色。

    在窗口首次显示后调用（此时 native hwnd 才有效）。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
    except Exception:
        return
    try:
        hwnd = int(window.winId())
    except Exception:
        return

    try:
        dwmapi = ctypes.windll.dwmapi
    except Exception:
        return

    caption = ctypes.c_int(_colorref(caption_hex))
    text = ctypes.c_int(_colorref(text_hex))

    # 优先 Win11：精确标题栏颜色 + 浅色文字
    if (
        dwmapi.DwmSetWindowAttribute(
            hwnd, _DWMWA_CAPTION_COLOR, ctypes.byref(caption), ctypes.sizeof(caption)
        )
        == 0
    ):
        dwmapi.DwmSetWindowAttribute(
            hwnd, _DWMWA_TEXT_COLOR, ctypes.byref(text), ctypes.sizeof(text)
        )
        return

    # 回退 Win10 1809+：沉浸式深色标题栏（用系统深色主题色）
    enabled = ctypes.c_int(1)
    dwmapi.DwmSetWindowAttribute(
        hwnd,
        _DWMWA_USE_IMMERSIVE_DARK_MODE,
        ctypes.byref(enabled),
        ctypes.sizeof(enabled),
    )
