import os
from pathlib import Path
import tempfile
import unittest

from Configs.maintenance import packages


AP = "re_cs_02_ap"
X86 = "x86_jp_skylake"


def recipe(directory, text):
    path = packages.FEED / directory / "Makefile"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.iperf = recipe("net/iperf3", "PKG_VERSION:=3.22\nPKG_RELEASE:=1\n"
                            "PKG_HASH:=1c0d0fb02c52626111d6e132db80edfbf27bbaff8bd9245df2a371dcb0b35a92\n")

    def x86_feed(self):
        for directory, (version, digest, _, _) in packages.X86.items():
            text = f"PKG_VERSION:={version}\nPKG_RELEASE:=2\nPKG_HASH:={digest}\n"
            name = Path(directory).name
            if name in packages.COMMITS:
                text += "PKG_BUILD_DEPENDS:=golang/host\n"
            if name in ("docker", "dockerd"):
                text += "PKG_GIT_SHORT_COMMIT:=1234567 # build\n"
            if name in ("docker", "containerd"):
                text += "GO_PKG_INSTALL_EXTRA:=Makefile\n\n"
            if name == "dockerd":
                for dep in ("containerd", "runc", "tini"):
                    text += f"\t$(call EnsureVendoredVersion,{dep})\n"
                text += "ifeq ($(KERNEL_SECCOMP),y)\nBUILDTAGS += seccomp\nendif\n"
            if name == "runc":
                text += "ifeq ($(CONFIG_KERNEL_SECCOMP_FILTER),y)\nBUILDTAGS += seccomp\nendif\n"
            recipe(directory, text)
        recipe("utils/tini", "PKG_VERSION:=0.19.0\n")
        recipe("lang/golang/golang1.27", "GO_VERSION_MAJOR_MINOR:=1.27\nGO_VERSION_PATCH:=5\n"
               f"PKG_HASH:={packages.GO_HASH}\n")

    def test_ap_only_needs_iperf(self):
        self.assertEqual(packages.apply(AP), {"iperf3": "3.22.2"})
        self.assertEqual(packages.verify(AP), packages.apply(AP))
        self.assertFalse(packages.DEST.exists())

    def test_docker_versions_and_patch_verified_together(self):
        self.x86_feed()
        with self.assertRaises(ValueError):
            packages.verify(X86)
        versions = packages.apply(X86)
        self.assertEqual(versions["docker"], versions["dockerd"])
        self.assertEqual(versions, packages.apply(X86))
        self.assertEqual(versions, packages.verify(X86))
        for dep in ("containerd", "runc"):
            self.assertIn(f"+ARG {dep.upper()}_VERSION=v{versions[dep]}\n", packages.DEST.read_text())
        packages.DEST.write_text("changed")
        with self.assertRaisesRegex(ValueError, "runtime patch"):
            packages.verify(X86)

    def test_changed_input_does_not_partially_update_feed(self):
        self.x86_feed()
        recipe("utils/tini", "PKG_VERSION:=0.20.0\n")
        before = self.iperf.read_bytes()
        with self.assertRaisesRegex(ValueError, "runtime dependencies"):
            packages.apply(X86)
        self.assertEqual(self.iperf.read_bytes(), before)
        self.assertFalse(packages.DEST.exists())

    def test_no_missing_dependency_checks(self):
        self.x86_feed()
        path = packages.FEED / "utils/dockerd/Makefile"
        path.write_text(path.read_text().replace("EnsureVendoredVersion,runc", "removed"))
        with self.assertRaisesRegex(ValueError, "runc version check"):
            packages.apply(X86)

    def test_compiler_hash_is_verified(self):
        self.x86_feed()
        packages.apply(X86)
        recipe("lang/golang/golang1.27", "GO_VERSION_MAJOR_MINOR:=1.27\nGO_VERSION_PATCH:=5\n"
               f"PKG_HASH:={'b'*64}\n")
        with self.assertRaisesRegex(ValueError, "Go 1.27.5 source hash"):
            packages.verify(X86)

    def test_newer_docker_stack_is_untouched(self):
        self.x86_feed()
        for name, version in (("docker", "29.11.0"), ("dockerd", "29.11.0"),
                              ("containerd", "2.4.5"), ("runc", "1.6.2")):
            recipe(f"utils/{name}", f"PKG_VERSION:={version}\nPKG_HASH:={'a'*64}\n")
        self.assertEqual(packages.apply(X86)["docker"], "29.11.0")
        self.assertFalse(packages.DEST.exists())

    def test_newer_release_is_preserved_but_bad_hash_is_rejected(self):
        packages.apply(AP)
        self.iperf.write_text(f"PKG_VERSION:=3.22.2\nPKG_HASH:={'a'*64}\n")
        with self.assertRaisesRegex(ValueError, "source hash"):
            packages.verify(AP)
        newer = f"PKG_VERSION:=3.22.10\nPKG_HASH:={'b'*64}\n"
        self.iperf.write_text(newer)
        self.assertEqual(packages.apply(AP), {"iperf3": "3.22.10"})
        self.assertEqual(self.iperf.read_text(), newer)
