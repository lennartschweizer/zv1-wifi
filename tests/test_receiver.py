"""Synthetic data only. Neither a camera nor a network connection is required."""

import io
import socket
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

import zv1

IMAGE = b"\xff\xd8" + bytes(range(256)) * 300 + b"\xff\xd9"
LATEST = "DSC00003.JPG"


def field(value):
    return bytes([len(value) + 1]) + (value + "\0").encode("utf-16le")


def metadata(name, taken):
    header = bytearray(52)
    struct.pack_into("<I", header, 8, len(IMAGE))
    return bytes(header) + field(name) + field(taken)


def packet(kind, body=b""):
    return struct.pack("<II", 8 + len(body), kind) + body


def response(number, content=None, *, truncate=False):
    end = packet(7, struct.pack("<HI", 0x2001, number))
    if content is None:
        return end
    tx = struct.pack("<I", number)
    data = content[:-1] if truncate else content
    return (
        packet(9, tx + struct.pack("<Q", len(content)))
        + packet(10, tx + data[:10])
        + packet(12, tx + data[10:])
        + end
    )


def dialogue(truncate):
    # Handles arrive in reverse order. A newer video must be skipped.
    return b"".join(
        [
            packet(2, struct.pack("<I", 17) + bytes(16)),
            response(0),
            response(1, struct.pack("<II", 1, 42)),
            response(2, struct.pack("<IIII", 3, 5, 6, 7)),
            response(3, metadata("DSC00004.JPG", "20240101T000000")),
            response(4, metadata(LATEST, "20240102T000000")),
            response(5, metadata("C0000001.MP4", "20240103T000000")),
            packet(13),
            response(6, IMAGE, truncate=truncate),
            response(7),
        ]
    )


def channel(stream):
    sock = Mock(spec=socket.socket)
    sock.recv.side_effect = io.BytesIO(stream).read
    sock.__enter__ = Mock(return_value=sock)
    sock.__exit__ = Mock(return_value=False)
    return sock


class ReceiverTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.out = Path(folder).resolve() / "Pictures" / "Sony ZV-1"
        self.enterContext(patch.object(zv1, "DEST", self.out))
        self.enterContext(patch.object(zv1.psutil, "process_iter", return_value=[]))
        self.enterContext(patch.object(sys, "argv", ["zv1.py"]))
        self.log = self.enterContext(redirect_stdout(io.StringIO()))

    def run_camera(self, *, truncate=False):
        command = channel(dialogue(truncate))
        events = channel(packet(4))
        with (
            patch.object(zv1, "windows_lookup", return_value="camera"),
            patch.object(zv1, "computer_id", return_value=bytes(16)),
            patch.object(socket, "gethostname", return_value="test"),
            patch.object(socket, "create_connection", side_effect=[command, events]),
        ):
            zv1.main()
        requests = [item.args[0] for item in command.sendall.call_args_list]
        ops = [p for p in requests if struct.unpack_from("<I", p, 4)[0] == 6]
        self.assertEqual(
            [struct.unpack_from("<H", p, 12)[0] for p in ops],
            [0x1002, 0x1004, 0x1007, 0x1008, 0x1008, 0x1008, 0x1009, 0x1003],
        )
        self.assertEqual(struct.unpack_from("<I", ops[-2], 18)[0], 6)
        self.assertIn(packet(14), requests)

    def test_latest_jpeg_and_duplicate(self):
        self.run_camera()
        self.assertEqual((self.out / LATEST).read_bytes(), IMAGE)
        self.run_camera()
        self.assertIn("identical", self.log.getvalue())
        self.assertEqual(list(self.out.iterdir()), [self.out / LATEST])

    def test_incomplete_transfer_saves_nothing(self):
        with self.assertRaisesRegex(zv1.StopTransfer, "Short response"):
            self.run_camera(truncate=True)
        self.assertFalse(self.out.exists())

    def test_name_conflict_does_not_replace_file(self):
        self.out.mkdir(parents=True)
        target = self.out / LATEST
        original = b"x" * len(IMAGE)
        target.write_bytes(original)
        with self.assertRaisesRegex(zv1.StopTransfer, "Nothing was overwritten"):
            self.run_camera()
        self.assertEqual(target.read_bytes(), original)

    def test_named_file_can_be_undated(self):
        chosen = zv1.Photo(1, LATEST, len(IMAGE), "")
        with patch.object(zv1, "images", return_value=[chosen]):
            self.assertEqual(zv1.select_photo(None, LATEST.lower()), chosen)
            with self.assertRaises(zv1.StopTransfer):
                zv1.select_photo(None, None)
            with self.assertRaises(zv1.StopTransfer):
                zv1.select_photo(None, "DSC00007.JPG")

    def test_path_rejected(self):
        with self.assertRaises(zv1.StopTransfer):
            zv1.save_photo("../x.JPG", IMAGE)
        self.assertFalse(self.out.exists())

    def test_check_does_not_open_photo_session(self):
        sys.argv.append("--check")
        with (
            patch.object(zv1, "windows_lookup", return_value=None),
            patch.object(zv1, "transfer") as transfer,
        ):
            zv1.main()
            transfer.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_discovery_limits(self):
        valid = b"<root><device><manufacturer>Sony</manufacturer><modelName>ZV-1</modelName></device></root>"
        self.assertTrue(zv1.camera_identity(valid))
        self.assertFalse(zv1.camera_identity(valid.replace(b"ZV-1", b"ZV-10")))
        with patch.object(zv1.http.client, "HTTPConnection") as http:
            self.assertFalse(
                zv1.is_expected_device(urlsplit("http://127.0.0.1/test.xml"))
            )
            http.assert_not_called()
        with patch.object(zv1.subprocess, "run") as discovery:
            for status in (3, 4, 5):
                discovery.return_value.returncode = status
                with self.assertRaises(zv1.StopTransfer):
                    zv1.windows_lookup()


if __name__ == "__main__":
    unittest.main()
