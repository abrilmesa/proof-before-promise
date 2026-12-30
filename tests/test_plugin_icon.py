"""The plugin icon must meet Claude Code's catalog requirements and stay in step with its vector source.

Requirements, from `claude plugin validate --profile directory` (finding ICON_MISSING):
a square PNG or JPEG inside the plugin, referenced by `icon` in plugin.json (or at
.claude-plugin/icon.png), 512 to 2048 px on each side, under 2 MB; SVG and WebP are
not accepted as the icon itself.
"""

import hashlib
import json
import re
import struct
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "proof-before-promise-plugin"
SVG_NS = "{http://www.w3.org/2000/svg}"


def png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    """Parse PNG chunks, checking the signature and every CRC."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    chunks, i = [], 8
    while i < len(data):
        (length,) = struct.unpack(">I", data[i:i + 4])
        kind, body = data[i + 4:i + 8], data[i + 8:i + 8 + length]
        (crc,) = struct.unpack(">I", data[i + 8 + length:i + 12 + length])
        assert zlib.crc32(kind + body) & 0xFFFFFFFF == crc, f"bad CRC in {kind!r}"
        chunks.append((kind, body))
        i += 12 + length
    return chunks


class IconRequirementTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.icon = (PLUGIN / self.manifest["icon"]).resolve()

    def test_manifest_references_a_png_inside_the_plugin(self):
        self.assertEqual(self.manifest["icon"], "assets/icon.png")
        self.assertTrue(self.icon.is_file())
        self.assertTrue(str(self.icon).startswith(str(PLUGIN.resolve())))

    def test_png_is_square_within_512_to_2048_px_and_under_2_mb(self):
        data = self.icon.read_bytes()
        chunks = png_chunks(data)
        self.assertEqual(chunks[0][0], b"IHDR")
        width, height, depth, color_type = struct.unpack(">IIBB", chunks[0][1][:10])
        self.assertEqual(width, height)
        self.assertTrue(512 <= width <= 2048, width)
        self.assertEqual((depth, color_type), (8, 6))  # 8-bit RGBA
        self.assertLess(len(data), 2 * 1024 * 1024)
        self.assertEqual(chunks[-1][0], b"IEND")

    def test_png_decodes_to_the_declared_size_with_transparent_corners(self):
        chunks = png_chunks(self.icon.read_bytes())
        width = struct.unpack(">I", chunks[0][1][:4])[0]
        raw = zlib.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"))
        stride = width * 4 + 1
        self.assertEqual(len(raw), stride * width)
        self.assertEqual(raw[1 + 3], 0, "the rounded tile should leave the corner transparent")
        centre = (width // 2) * stride + 1 + (width // 2) * 4
        self.assertEqual(raw[centre + 3], 255)


class IconSourceTests(unittest.TestCase):
    def setUp(self):
        self.svg_text = (PLUGIN / "assets" / "icon.svg").read_text(encoding="utf-8")
        self.svg = ET.fromstring(self.svg_text)

    def test_svg_is_a_square_self_contained_vector_with_no_text_or_images(self):
        self.assertEqual(self.svg.tag, SVG_NS + "svg")
        self.assertEqual(self.svg.get("viewBox"), "0 0 1024 1024")
        tags = {element.tag.replace(SVG_NS, "") for element in self.svg.iter()}
        self.assertFalse(tags & {"text", "image", "use", "foreignObject", "style", "script"}, tags)
        self.assertNotRegex(self.svg_text, r"https?://(?!www\.w3\.org/2000/svg)")

    def test_svg_uses_only_dashboard_palette_colours(self):
        palette = set(re.findall(r"--\w+:\s*(#[0-9a-f]{6})", (ROOT / "web" / "styles.css").read_text(encoding="utf-8")))
        used = set(re.findall(r'(?:fill|stroke)="(#[0-9a-f]{6})"', self.svg_text))
        self.assertTrue(used)
        self.assertLessEqual(used - {"#ffffff"}, palette)

    def test_png_records_the_hash_of_the_current_svg(self):
        chunks = png_chunks((PLUGIN / "assets" / "icon.png").read_bytes())
        text = dict(body.split(b"\x00", 1) for kind, body in chunks if kind == b"tEXt")
        self.assertEqual(text[b"Source-SVG-SHA256"].decode(), hashlib.sha256(self.svg_text.encode("utf-8")).hexdigest())

    def test_generator_reproduces_both_files_byte_for_byte(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "plugin_icon.py"), "--check"],
                                capture_output=True, text=True, timeout=300, env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
