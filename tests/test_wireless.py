from hashlib import sha256
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from Configs.maintenance import wireless


class WirelessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        for path in wireless.PATCHES:
            path.parent.mkdir(parents=True)
        wireless.KERNEL.write_text(
            "LINUX_VERSION-6.18 = .55\n"
            "LINUX_KERNEL_HASH-6.18.55 = f410638061a165c12f42ab871d2f3fcd525515359b5faeee80969cff84524df9\n"
        )
        # Use short stand-ins for the upstream Makefiles and the removed patch.
        # Test the real kernel metadata and the shipped patches verbatim.
        hostapd = b"PKG_NAME:=hostapd\nPKG_RELEASE:=4\n"
        nat46 = b"PKG_NAME:=nat46\nPKG_SOURCE_VERSION:=adb2f72e6fb81ee11b54513d384b68e3c3d93464\n"
        revert = b"Revert delayed association pruning\n"
        wireless.HOSTAPD.write_bytes(hostapd)
        wireless.NAT46.write_bytes(nat46)
        wireless.REVERT.write_bytes(revert)
        checksums = patch.multiple(
            wireless,
            HOSTAPD_SHA=sha256(hostapd).hexdigest(),
            NAT46_SHA=sha256(nat46).hexdigest(),
            HOSTAPD_R5_SHA=sha256(hostapd.replace(b":=4", b":=5")).hexdigest(),
            REVERT_SHA=sha256(revert).hexdigest(),
        )
        checksums.start()
        self.addCleanup(checksums.stop)

    def test_reapply_preserves_kernel_and_replaces_unsafe_pruning(self):
        original = wireless.KERNEL.read_bytes()
        nat46 = wireless.NAT46.read_bytes()
        wireless.apply()
        self.assertEqual(wireless.apply(), wireless.verify())
        self.assertEqual(wireless.KERNEL.read_bytes(), original)
        self.assertEqual(wireless.NAT46.read_bytes(), nat46)
        self.assertFalse(wireless.REVERT.exists())
        self.assertIn("PKG_RELEASE:=5", wireless.HOSTAPD.read_text())
        for path in wireless.PATCHES:
            self.assertEqual(path.read_bytes(), (wireless.PAYLOAD / path.name).read_bytes())

    def test_refuse_changed_inputs_before_writing(self):
        for path in (wireless.KERNEL, wireless.HOSTAPD, wireless.REVERT, wireless.NAT46):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(original + b"# drift\n")
                with self.assertRaises(ValueError):
                    wireless.apply()
                self.assertFalse(any(p.exists() for p in wireless.PATCHES))
                self.assertTrue(wireless.REVERT.is_file())
                path.write_bytes(original)

    def test_reject_existing_or_tampered_patch(self):
        path = next(iter(wireless.PATCHES))
        path.write_bytes(b"unreviewed")
        with self.assertRaises(ValueError):
            wireless.apply()
        self.assertEqual(path.read_bytes(), b"unreviewed")
        path.unlink()
        wireless.apply()
        for path in wireless.PATCHES:
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    wireless.verify()
                path.write_bytes(original)
        wireless.REVERT.write_bytes(b"restored")
        with self.assertRaises(ValueError):
            wireless.verify()
