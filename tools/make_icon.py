"""生成 Windows 应用图标（多尺寸 ICO + PNG），开发工具。"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QBuffer, QByteArray, Qt  # noqa: E402
from PyQt5.QtGui import QImage  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from lifetrack.ui.icons import make_logo  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]


def image_bytes(image: QImage) -> bytes:
    buffer = QByteArray()
    device = QBuffer(buffer)
    device.open(QBuffer.WriteOnly)
    image.save(device, "PNG")
    device.close()
    return bytes(buffer)


def main() -> None:
    QApplication(sys.argv)
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    base = make_logo(256).toImage()
    base.save(str(assets / "logo.png"))

    entries = []
    offset = 6 + 16 * len(SIZES)
    for size in SIZES:
        image = base.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        data = image_bytes(image)
        width_byte = 0 if size >= 256 else size
        height_byte = 0 if size >= 256 else size
        entries.append(
            struct.pack(
                "<BBBBHHII",
                width_byte,
                height_byte,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
            + data
        )
        offset += len(data)

    header = struct.pack("<HHH", 0, 1, len(SIZES))
    payload = header + b"".join(entries)
    (assets / "lifetrack.ico").write_bytes(payload)
    print(f"生成 {assets / 'lifetrack.ico'} ({len(payload)} bytes)")
    print(f"生成 {assets / 'logo.png'}")


if __name__ == "__main__":
    main()
