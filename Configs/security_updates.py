#!/usr/bin/env python3
"""WRT-CONTAINER hooks. Run in the disposable OpenWrt source checkout."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from maintenance import packages, wireless
from maintenance.check_config import check_config

AP = "re_cs_02_ap"
X86 = "x86_jp_skylake"
AP_SOURCE = "f9b0ce7650fdcc7f4793256a3ae43c1132e2bc49"
# Import matching patches with reviewed userland recipes. Keep the
# vendor kernel, radio stack, board files and toolchain on the tested base.
UPSTREAM = "b84931d5b1951dbbf320bb0f5d0c0e8dfbba4948"
RECIPES = (
    "package/system/ca-certificates", "package/system/ubus", "package/system/rpcd",
    "package/system/procd", "package/network/services/uhttpd",
    "package/network/services/dropbear", "package/network/utils/iwinfo",
    "package/libs/ustream-ssl", "package/libs/libubox", "package/libs/libevent2",
    "package/libs/openssl", "package/libs/mbedtls",
)
# New procd helpers depend on a newer base-files API. Retain the vendor
# Dropbear bridge-rebind hook and key defaults, but update its C patches.
VENDOR = ("package/system/procd/files", "package/network/services/dropbear/files",
          "package/network/services/dropbear/Config.in")
AP_FEED = "8d50d4ea3f11eef6f8fcc889cd35ba6fcb530481"
AP_PATCH = Path(__file__).resolve().parent / "maintenance/ap-feed.patch"
# Whole Makefile hashes after the small feed patch. Keep the original Go
# build layout and apply the GCC 15 workaround together with the usteer fix.
FEED_HASHES = {
    "net/usteer/Makefile": "2c2dbb0a75321ce2e3ab0ce6b43aafecced4154989e3fe45838783c92fa29353",
    "lang/golang/golang1.27/Makefile": "18b833bf42d7a3026bfdbb818768220da11308f292fd7c0419f284b4d2882b7f",
}


def git(*args, cwd="."):
    return subprocess.check_output(["git", *args], text=True, cwd=cwd).strip()


def require_head(revision, cwd="."):
    if git("rev-parse", "HEAD", cwd=cwd) != revision:
        raise ValueError(f"{cwd}: unreviewed AP revision, check the profile pins")


def overlay_paths():
    return (*RECIPES, *(":(exclude)" + path for path in VENDOR))


def check_tree(ref):
    # Compare both tracked content and the file set, including removed patches.
    git("diff", "--exit-code", "--no-ext-diff", ref, "--", *overlay_paths())
    git("diff", "--exit-code", "HEAD", "--", *VENDOR)
    if git("ls-files", "--others", "--", *RECIPES):
        raise ValueError("Unexpected files in the AP recipe overlay")


def apply_source():
    require_head(AP_SOURCE)
    if subprocess.call(["git", "cat-file", "-e", UPSTREAM + "^{commit}"],
                       stderr=subprocess.DEVNULL):
        git("fetch", "--no-tags", "--depth=1",
            "https://github.com/immortalwrt/immortalwrt.git", UPSTREAM)
    if git("diff", "--name-only", UPSTREAM, "--", *overlay_paths()):
        check_tree("HEAD")
        # Also update this temporary index so obsolete tracked patches disappear
        # and newly added files are included in the pre-build check.
        git("restore", "--worktree", "--staged", "--source=" + UPSTREAM, "--", *overlay_paths())
    check_tree(UPSTREAM)
    wireless.apply()


def ap_feed(patch=False):
    root = Path("feeds/packages")
    require_head(AP_FEED, root)
    if patch and not git("diff", "--name-only", "HEAD", "--", *FEED_HASHES, cwd=root):
        git("apply", str(AP_PATCH), cwd=root)
    for path, expected in FEED_HASHES.items():
        if sha256((root / path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"{path}: missing or modified AP feed update")


def metadata(directory):
    text = (Path(directory) / "Makefile").read_text()
    return dict(re.findall(r"^(PKG_(?:SOURCE_VERSION|SOURCE_DATE|VERSION|RELEASE|HASH|MIRROR_HASH)):?=(\S+)", text, re.M))


def verify(profile):
    result = {"profile": profile, "feeds": packages.verify(profile)}
    if profile == AP:
        require_head(AP_SOURCE)
        check_tree(UPSTREAM)
        ap_feed()
        result.update(upstream=UPSTREAM, patches=wireless.verify(), feed_hashes=FEED_HASHES)
    recipes = {path: metadata(path) for path in RECIPES}
    # Both images expose LuCI via uhttpd-mod-ubus. Refuse older overrides.
    http = recipes["package/network/services/uhttpd"]
    date = http["PKG_SOURCE_DATE"]
    if date < "2026-11-05" or (date == "2026-11-05" and
            http["PKG_SOURCE_VERSION"] != "93b05e0b65d91c23c5aa8fdde378df1f174ec71d"):
        raise ValueError("uhttpd lacks the reviewed /ubus security fixes")
    result["packages"] = recipes
    result["checks"] = check_config(profile, Path(".config").read_text())
    print(f"{profile}: {result['checks']} effective settings passed", file=sys.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("source", "feeds", "verify"))
    parser.add_argument("profile", choices=(AP, X86))
    args = parser.parse_args()
    if args.stage == "source":
        if args.profile != AP:
            parser.error("Only the AP uses a source overlay")
        apply_source()
    elif args.stage == "feeds":
        if args.profile == AP:
            ap_feed(patch=True)
        packages.apply(args.profile)
    else:
        print(json.dumps(verify(args.profile), indent=2))


if __name__ == "__main__":
    main()
