"""WebSocket framing used by the DevTools client (no browser needed)."""

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cdp_client import encode_frame, extended_length_size, frame_payload_length  # noqa: E402

MASK = b"\x01\x02\x03\x04"


def unmask(frame: bytes, offset: int) -> str:
    mask, body = frame[offset:offset + 4], frame[offset + 4:]
    return bytes(b ^ mask[i % 4] for i, b in enumerate(body)).decode("utf-8")


class FramingTests(unittest.TestCase):
    def test_short_frame_is_final_masked_text(self):
        frame = encode_frame('{"id":1}', MASK)
        self.assertEqual(frame[0], 0x81)
        self.assertEqual(frame[1], 0x80 | 8)
        self.assertEqual(unmask(frame, 2), '{"id":1}')

    def test_medium_and_large_frames_use_extended_lengths(self):
        for size, marker, width in ((300, 126, 2), (70000, 127, 8)):
            text = "x" * size
            frame = encode_frame(text, MASK)
            self.assertEqual(frame[1], 0x80 | marker)
            self.assertEqual(extended_length_size(frame[1]), width)
            self.assertEqual(frame_payload_length(frame[1], frame[2:2 + width]), size)
            self.assertEqual(unmask(frame, 2 + width), text)

    def test_server_lengths_decode(self):
        self.assertEqual(frame_payload_length(0x05, b""), 5)
        self.assertEqual(frame_payload_length(126, struct.pack(">H", 1000)), 1000)
        self.assertEqual(frame_payload_length(127, struct.pack(">Q", 2 ** 20)), 2 ** 20)
        self.assertEqual(extended_length_size(0x05), 0)

    def test_non_ascii_text_round_trips(self):
        text = "“quote” — résumé"
        frame = encode_frame(text, MASK)
        self.assertEqual(unmask(frame, 2), text)


if __name__ == "__main__":
    unittest.main()
