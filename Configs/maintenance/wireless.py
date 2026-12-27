"""Install the RE-CS-02 kernel, wpad and nat46 fixes on VIKINGYFY f9b0ce7."""
from hashlib import sha256
from pathlib import Path

PAYLOAD = Path(__file__).resolve().with_suffix("")
KERNEL = Path("target/linux/generic/kernel-6.18")
HOSTAPD = Path("package/network/services/hostapd/Makefile")
NAT46 = Path("package/kernel/nat46/Makefile")
REVERT = HOSTAPD.parent / "patches/050-Fix-OpenWrt-13156.patch"

# These cover the entire pinned recipes, including the original source hashes.
KERNEL_SHA = "9c5a716f64517054bbd3f017c07abe1d7abba162587883ac122db79d6948fbe7"
HOSTAPD_SHA = "6b92b48275d84fb2967bb38130c665f0f4eacceb7068a18458d4a6d166a52cd1"
HOSTAPD_R5_SHA = "434302ec911f8de6dc570581d7449d4e8d1d9aa24f6cddf2b27dafe312028b4c"
NAT46_SHA = "a50e90e35132db34dbf41abc9ca6966fa54b42ca3d2db648ac824ed508840f4e"
REVERT_SHA = "c2ecdeeddae459bf4fe963ab931cd4b9347fff01df178d91c401234deee04b9a"
PATCHES = {
    # CVE-2026-98432, Linux stable a47406c769f7. Keep the NSS kernel ABI.
    KERNEL.parent / "backport-6.18/600-v6.18.56-ipv4-free-options-after-RCU-grace-period.patch":
        "176917f96808b3e2c1caa28f833a0338cbe1fc503eebc0c423ba39d1fef88a2c",
    # OpenWrt 26f3d55d12f2, advisory 2026-5. The pinned hostap 831364bf
    # archive already includes the PMKSA, SAE and mesh fixes (2026-2/3/4).
    HOSTAPD.parent / "patches/043-radius-fix-message-authenticator-length.patch":
        "57a64c2af857943347471f0e7aabdfead019c569a65824f003e504f54b8c29be",
    # GHSA-hrc2-34cc-g8m5, after the downstream QSDK/NSS changes.
    NAT46.parent / "patches/123-validate-icmpv6-quote.patch":
        "ee98e884ce46023e18ecc75cec3509309f4d5c3be381352ec4e90b4ee9fc753d",
}


def _check(path, digest):
    if not path.is_file() or path.is_symlink() or sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"{path}: missing or changed file, review the AP backport")


def apply():
    if not REVERT.exists():
        return verify()  # Only accept a complete, previously applied update.
    _check(KERNEL, KERNEL_SHA)
    _check(HOSTAPD, HOSTAPD_SHA)
    _check(NAT46, NAT46_SHA)
    _check(REVERT, REVERT_SHA)
    for path, digest in PATCHES.items():
        _check(PAYLOAD / path.name, digest)
        if not path.parent.is_dir() or path.exists() or path.is_symlink():
            raise ValueError(f"{path}: unexpected patch directory or file")

    for path in PATCHES:
        path.write_bytes((PAYLOAD / path.name).read_bytes())
    # OpenWrt 514ed9c98ec0 restores pruning only after authorization.
    REVERT.unlink()
    HOSTAPD.write_bytes(HOSTAPD.read_bytes().replace(b"PKG_RELEASE:=4\n", b"PKG_RELEASE:=5\n"))
    return verify()


def verify():
    if REVERT.exists() or REVERT.is_symlink():
        raise ValueError(f"{REVERT}: unsafe association pruning is still enabled")
    expected = {KERNEL: KERNEL_SHA, HOSTAPD: HOSTAPD_R5_SHA, NAT46: NAT46_SHA, **PATCHES}
    for path, digest in expected.items():
        _check(path, digest)
    return {str(path): digest for path, digest in expected.items()}
