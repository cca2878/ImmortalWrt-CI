import contextlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "Configs"
sys.path.insert(0, str(CONFIGS))
import security_updates as security
from maintenance import check_config

WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/WRT-CONTAINER.yml").read_text())
STEPS = {step['name']: step.get('run', '') for step in WORKFLOW['jobs']['core']['steps']}


def commit(message):
    security.git('add', '.')
    security.git('-c', 'user.name=tests', '-c', 'user.email=test@example.org',
                 'commit', '-qm', message)
    return security.git('rev-parse', 'HEAD')


class BackportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        security.git("init", "-q")

    def test_restore_all_recipe_files_and_reject_drift(self):
        path = Path("package/example")
        path.mkdir(parents=True)
        makefile = path / 'Makefile'
        makefile.write_text('old')
        old_patch = path / 'old.patch'
        old_patch.touch()
        old = commit("vendor")
        makefile.write_text('fixed')
        old_patch.unlink()
        new_patch = path / 'new.patch'
        new_patch.touch()
        new = commit("upstream")
        security.git("checkout", "-q", old)
        with patch.multiple(security, AP_SOURCE=old, UPSTREAM=new, RECIPES=(str(path),)), \
                patch.object(security.wireless, 'apply'):
            security.apply_source()
            security.apply_source()
            self.assertFalse(old_patch.exists())
            self.assertTrue(new_patch.is_file())
            self.assertEqual(makefile.read_text(), 'fixed')
            old_patch.touch()
            with self.assertRaisesRegex(ValueError, 'Unexpected'):
                security.check_tree(new)
            old_patch.unlink()
            makefile.write_text('changed')
            with self.assertRaises(subprocess.CalledProcessError):
                security.apply_source()
            self.assertEqual(makefile.read_text(), 'changed')

    def test_pins_refuse_source_overrides(self):
        Path("sample").touch()
        commit("different")
        with self.assertRaisesRegex(ValueError, "revision"):
            security.apply_source()

    def test_pinned_feed_is_idempotent_and_checks_both_hashes(self):
        root = Path("feeds/packages")
        fixtures = ROOT / "tests/fixtures/security"
        for name in security.FEED_HASHES:
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_bytes((fixtures / f"{path.parent.name}.Makefile").read_bytes())
        with contextlib.chdir(root):
            security.git('init', '-q')
            revision = commit("feed")
        with patch.object(security, "AP_FEED", revision):
            with self.assertRaises(ValueError):
                security.ap_feed()
            security.ap_feed(patch=True)
            security.ap_feed(patch=True)
            security.ap_feed()
            for name in security.FEED_HASHES:
                path = root / name
                original = path.read_text()
                path.write_text(original + '# drift')
                with self.assertRaisesRegex(ValueError, "modified"):
                    security.ap_feed(patch=True)
                self.assertEqual(path.read_text(), original + '# drift')
                path.write_text(original)

    def test_profiles_require_web_fix_and_reject_modules_or_unwanted_features(self):
        for profile, expected in ((security.AP, check_config.AP), (security.X86, check_config.X86)):
            config = ''.join(f'CONFIG_{k}={v}\n' for k, v in expected.items() if v != 'n')
            self.assertEqual(len(expected), check_config.check_config(profile, config))
            with self.assertRaisesRegex(ValueError, 'uhttpd-mod-ubus'):
                check_config.check_config(profile, config.replace('CONFIG_PACKAGE_uhttpd-mod-ubus=y', ''))
            added = 'other=m' if profile == security.AP else 'filebrowser=y'
            with self.assertRaises(ValueError):
                check_config.check_config(profile, config + 'CONFIG_PACKAGE_' + added)
        with patch.object(security.packages, 'verify', return_value={}), \
                patch.object(security, 'metadata', return_value={'PKG_SOURCE_DATE': '2026-10-19'}):
            with self.assertRaisesRegex(ValueError, 'uhttpd'):
                security.verify(security.X86)

    def test_real_profile_hooks_and_pins(self):
        for profile in (security.X86, security.AP):
            path = CONFIGS / f"{profile}.yml"
            config = yaml.safe_load(path.read_text())
            hooks = config['hooks']
            for name, hook in hooks.items():
                script = subprocess.check_output([sys.executable, CONFIGS / 'wrt_cfg.py',
                                                  'hook', path, name], text=True)
                self.assertEqual(script, hook.strip())
                subprocess.run(['bash', '-n'], input=script, text=True, check=True)
            self.assertIn(' feeds ', hooks['after_feeds_update'])
            self.assertIn(' verify ', hooks['before_compile'])
            self.assertNotIn('filebrowser', config['config'])
            if profile == security.AP:
                self.assertEqual(config['branch'], security.AP_SOURCE)
                self.assertIn(' source ', hooks['after_clone'])
                subprocess.run(['bash', '-ec', hooks['before_feeds_update']], check=True)
                feeds = Path('feeds.conf').read_text()
                self.assertIn('^' + security.AP_FEED, feeds)
                self.assertEqual(feeds.count('src-git '), 5)
            else:
                self.assertNotIn('after_clone', hooks)
                self.assertEqual(config['branch'], 'openwrt-25.12')

    def test_install_only_listed_packages_and_default_all(self):
        Path('scripts').mkdir()
        feeds = Path('scripts/feeds')
        feeds.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        feeds.chmod(0o755)
        for profile in (security.AP, security.X86, 'x86_example'):
            env = dict(os.environ, WRT_CONF=profile, PATH_WORKDIR=str(ROOT.parent),
                       PATH_CI=ROOT.name, PATH_SRC=os.path.relpath(Path.cwd(), ROOT.parent),
                       PATH_DIAGNOSTICS=str(Path.cwd()))
            subprocess.run(['bash', '-eo', 'pipefail', '-c', STEPS['Install Feeds']],
                           env=env, capture_output=True, check=True)
            args = Path('feeds-install.log').read_text().split()
            names = (CONFIGS / f"{profile}.packages").read_text().split() if profile == security.AP else ['-a']
            self.assertEqual(args, ['install', *names])

    def test_cache_namespace_includes_recipe_and_profile_changes(self):
        generator = STEPS['Generate Cache Key']
        for profile in (security.AP, security.X86):
            env = dict(os.environ, WRT_CONF=profile, WRT_VER="upstream", WRT_HASH="src",
                       PATH_WORKDIR=str(ROOT.parent), PATH_CI=ROOT.name,
                       GITHUB_ENV=str(Path.cwd() / profile))
            subprocess.run(['bash', '-eo', 'pipefail', '-c', generator],
                           env=env, check=True, capture_output=True)
            values = Path(profile).read_text()
            self.assertIn(f'CACHE_SCOPE=upstream-{profile}-profile-v3-', values)
            self.assertIn("find maintenance", generator)
            self.assertIn('$WRT_CONF.packages', generator)


if __name__ == "__main__":
    unittest.main()
