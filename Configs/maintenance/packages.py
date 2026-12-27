"""Reviewed package feed updates. Run after feeds update, before indexing."""
from pathlib import Path
import re

FEED = Path("feeds/packages")
PATCH = Path(__file__).resolve().with_suffix("") / "010-docker-runtime-versions.patch"
DEST = FEED / "utils/dockerd/patches" / PATCH.name

# Old version and source SHA-256, replacement version and source SHA-256.
# C packages use the archives from immortalwrt/packages 2ae29a3b9159.
IPERF = {
    "net/iperf3": (
        "3.22", "1c0d0fb02c52626111d6e132db80edfbf27bbaff8bd9245df2a371dcb0b35a92",
        "3.22.2", "b9c1cc6c7e16152e0fff7921bd3a88d9d242c4670edf4df6ef815e89d9b260a4"),
}
X86 = {
    "net/curl": (
        "8.23.0", "8dadd7d2536a314f982ad05a651b713f426bf7d02cc2c76cffb9796f2218e6c5",
        "8.24.0", "fc2186817a3966cc99567da5d7284bcd5ed0538d654a634f666ebeeeebe4b174"),
    "libs/libseccomp": (
        "2.5.5", "248a2c8a4d9b9858aa6baf52712c34afefcf9c9e94b76dce02c1c9aa25fb3375",
        "2.6.2", "6b845d352c6d7887d8d134c43d86850d40f5dcee11ad1675c18197ae4d869d42"),
    # GitHub codeload archives from the tags used by each feed Makefile.
    "utils/docker": (
        "29.6.1", "74d14dd212b07cd3328989dc6a029dde2ebbe6a878199eaaafad54916f456194",
        "29.10.2", "484b866122bdd9a6487cba611b1dc8cd0fa1f5103555ea6fcfd313f3350b486b"),
    "utils/dockerd": (
        "29.6.1", "a97bd870c4b072b7d9cc053b2a806ca3d920f192f9dc6a662e17c1b69f56f2e1",
        "29.10.2", "caf374d29b3436b06a77c6878d305df061aab2c5fbac493f28ca4a5b257f5e5b"),
    "utils/containerd": (
        "2.2.5", "ca9c2084ab92b3ce073fa4e43f29a0cad33c2ea71d4e09777acfc082b90049db",
        "2.4.4", "2b0627201f26aae996f7b38497be1b1468b15f686a1222be3fd9f6cf1e7fe4f0"),
    "utils/runc": (
        "1.3.6", "8816e8d4181d13012d16733e837425f5f67df57dfac28bc58a68f7dfcd54291b",
        "1.6.1", "16e797f1f03e17847156f897a5818aed80a68d567480e96350ab7e696af84ad8"),
}
COMMITS = {
    "docker": "57d3ebd", "dockerd": "d47b472",
    "containerd": "575b6ec1f834632945ce544c157809932e75af95",
    "runc": "37b7bd4ed6b544b5fe01ef2787252aff23531f21",
}
# https://go.dev/dl/ (go1.27.5.src.tar.gz)
GO_HASH = "72b8bac669666b1a72706f0703babf8936f316183afd4cdc479adb2a59b34779"


def _get(text, key):
    values = re.findall(rf"^{key}:=(.*)$", text, re.M)
    if len(values) != 1:
        raise ValueError(f"Expected one {key} assignment")
    return values[0].partition("#")[0].strip()


def _set(text, key, value):
    _get(text, key)  # Reject ambiguous or changed assignments before editing.
    return re.sub(rf"^{key}:=[ \t]*[^\s#]+", f"{key}:={value}", text, flags=re.M)


def _version(value):
    if not re.fullmatch(r"\d+(?:\.\d+)+", value):
        raise ValueError(f"Unknown package version {value}")
    return tuple(map(int, value.split(".")))


def _docker(name, text, update):
    # Use the feed's Go 1.27 compiler. Include go:embed resources from the
    # vendored CLI JSON schemas and containerd's NRI and urfave modules.
    key = "PKG_GIT_SHORT_COMMIT" if name in ("docker", "dockerd") else "PKG_SOURCE_VERSION"
    if update:
        text = text.replace("PKG_BUILD_DEPENDS:=golang/host", "PKG_BUILD_DEPENDS:=golang1.27/host")
        if key == "PKG_GIT_SHORT_COMMIT":
            text = _set(text, key, COMMITS[name])
        else:
            text = text.replace("PKG_RELEASE:=1\n", f"PKG_RELEASE:=1\n{key}:={COMMITS[name]}\n")
        if name in ("docker", "containerd"):
            text = re.sub(r"^GO_PKG_INSTALL_EXTRA:=.*?(?=\n\n)", "GO_PKG_INSTALL_ALL:=1", text, flags=re.M | re.S)
        if name == "dockerd":
            text = text.replace("ifeq ($(KERNEL_SECCOMP),y)", "ifeq ($(CONFIG_KERNEL_SECCOMP),y)")
    if _get(text, key) != COMMITS[name] or "golang1.27/host" not in _get(text, "PKG_BUILD_DEPENDS").split():
        raise ValueError(f"{name}: check Git revision and Go dependency")
    if name in ("docker", "containerd") and _get(text, "GO_PKG_INSTALL_ALL") != "1":
        raise ValueError(f"{name}: missing vendor resources")
    if name == "dockerd":
        for dep in ("containerd", "runc", "tini"):
            if f"$(call EnsureVendoredVersion,{dep})" not in text:
                raise ValueError(f"dockerd: missing {dep} version check")
    if name in ("dockerd", "runc"):
        option = "CONFIG_KERNEL_SECCOMP" if name == "dockerd" else "CONFIG_KERNEL_SECCOMP_FILTER"
        if f"ifeq ($({option}),y)\nBUILDTAGS += seccomp" not in text:
            raise ValueError(f"{name}: missing seccomp build flag")
    return text


def _runtime(versions, changes):
    if versions["docker"] != versions["dockerd"]:
        raise ValueError("Docker CLI and daemon must match")
    if versions["dockerd"] != X86["utils/dockerd"][2]:
        if DEST.exists() or any((FEED / f"utils/{name}/Makefile") in changes for name in COMMITS):
            raise ValueError("Review mixed Docker runtime versions")
        return  # A newer Docker stack must use its own dependency checks.

    tini = _get((FEED / "utils/tini/Makefile").read_text(), "PKG_VERSION")
    if tini != "0.19.0" or any(versions[p] != X86[f"utils/{p}"][2] for p in COMMITS):
        raise ValueError("Review changed Docker runtime dependencies")
    versions["tini"] = tini
    go = (FEED / "lang/golang/golang1.27/Makefile").read_text()
    series = _get(go, "GO_VERSION_MAJOR_MINOR")
    versions["go"] = series + "." + _get(go, "GO_VERSION_PATCH")
    if series != "1.27" or _version(versions["go"]) < (1, 27, 5):
        raise ValueError("Docker requires Go 1.27.5 or later")
    if versions["go"] == "1.27.5" and _get(go, "PKG_HASH") != GO_HASH:
        raise ValueError("Unexpected Go 1.27.5 source hash")

    if DEST.is_symlink() or DEST.parent.is_symlink():
        raise ValueError(f"Unexpected symlink: {DEST}")
    if not DEST.exists() and (FEED / "utils/dockerd/Makefile") in changes:
        changes[DEST] = PATCH.read_text()
    elif not DEST.is_file() or DEST.read_bytes() != PATCH.read_bytes():
        raise ValueError(f"Missing or altered runtime patch: {DEST}")


def _plan(profile):
    recipes = IPERF.copy()
    if profile == "x86_jp_skylake":
        recipes.update(X86)
    elif profile != "re_cs_02_ap":
        raise ValueError(f"Unexpected profile {profile}")

    changes, versions = {}, {}
    for directory, (old, before, new, after) in recipes.items():
        path = FEED / directory / "Makefile"
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        text = path.read_text()
        current, digest = _get(text, "PKG_VERSION"), _get(text, "PKG_HASH")
        name = path.parent.name
        if _version(current) > _version(new) and re.fullmatch("[0-9a-f]{64}", digest):
            versions[name] = current  # Prefer newer upstream releases.
            continue
        update = (current, digest) == (old, before)
        if update:
            for key, value in (("PKG_VERSION", new), ("PKG_HASH", after), ("PKG_RELEASE", "1")):
                text = _set(text, key, value)
        elif (current, digest) != (new, after):
            raise ValueError(f"{path}: unreviewed version or source hash ({current})")
        if name in COMMITS:
            text = _docker(name, text, update)
        versions[name] = new
        if update:
            changes[path] = text

    if "dockerd" in versions:
        _runtime(versions, changes)
    return changes, versions


def apply(profile):
    changes, _ = _plan(profile)
    for path, content in changes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return verify(profile)


def verify(profile):
    changes, versions = _plan(profile)
    if changes:
        raise ValueError(f"Package updates missing: {list(changes)}")
    return versions
