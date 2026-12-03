"""Installer tests with mocked release downloads and package-manager commands."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def run_installer(self, *args, dependencies="gtk3 nss libnotify libxss at-spi2-core xdg-utils",
                      fail_download=False):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            bin_dir = home / "bin"
            bin_dir.mkdir()
            release = {
                "assets": [
                    {"browser_download_url": "https://example.test/Eva-2.5.0.AppImage"},
                    {"browser_download_url": "https://example.test/eva-2.5.0.pacman"},
                ]
            }
            (home / "release.json").write_text(json.dumps(release))
            (home / "deps").write_text(dependencies)
            (bin_dir / "curl").write_text(
                "#!/bin/bash\n"
                'if [[ " $* " == *" -o "* ]]; then\n'
                '  while [[ $# -gt 0 ]]; do\n'
                '    if [[ "$1" == -o ]]; then\n'
                '      if [[ "${FAIL_DOWNLOAD:-}" == 1 ]]; then printf "partial" > "$2"; exit 22; fi\n'
                '      printf "mock asset" > "$2"; exit 0\n'
                '    fi\n'
                '    shift\n'
                '  done\n'
                "fi\n"
                'cat "$HOME/release.json"\n'
            )
            (bin_dir / "pacman").write_text(
                "#!/bin/bash\n"
                'case "$1" in\n'
                '  -Qip) printf "Depends On : %s\\n" "$(cat "$HOME/deps")" ;;\n'
                '  -Si) [[ " $(cat "$HOME/deps") " != *" http-parser "* && " $(cat "$HOME/deps") " != *" libappindicator-gtk3 "* ]] ;;\n'
                '  *) exit 55 ;;\n'
                "esac\n"
            )
            (bin_dir / "sudo").write_text(
                '#!/bin/bash\nprintf "%s\\n" "$*" >> "$HOME/sudo-calls"\n'
            )
            for file in bin_dir.iterdir():
                file.chmod(0o755)
            env = dict(os.environ, HOME=temp, EVA_REPO="AmanicX/eva",
                       PATH=f"{bin_dir}:{os.environ['PATH']}",
                       FAIL_DOWNLOAD="1" if fail_download else "0")
            appimage = home / ".local/bin/eva.AppImage"
            if fail_download:
                appimage.parent.mkdir(parents=True)
                appimage.write_text("old version")
            result = subprocess.run(
                ["bash", str(ROOT / "install.sh"), *args],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=10,
            )
            calls = (home / "sudo-calls").read_text() if (home / "sudo-calls").exists() else ""
            return result, calls, appimage.read_text() if appimage.exists() else None

    def test_auto_arch_uses_appimage_without_sudo(self):
        result, calls, appimage = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(appimage, "mock asset")
        self.assertFalse(calls)

    def test_broken_native_package_refused_without_sudo(self):
        result, calls, appimage = self.run_installer(
            "--package", dependencies="gtk3 http-parser libappindicator-gtk3"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("http-parser", result.stderr)
        self.assertIn("--appimage", result.stderr)
        self.assertFalse(calls)
        self.assertIsNone(appimage)

    def test_fixed_native_package_uses_pacman(self):
        result, calls, _ = self.run_installer("--package")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pacman -U", calls)

    def test_failed_download_preserves_existing_appimage(self):
        result, calls, appimage = self.run_installer("--appimage", fail_download=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(calls)
        self.assertEqual(appimage, "old version")


if __name__ == "__main__":
    unittest.main()
