"""Installer tests with mocked release downloads and package-manager commands."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def run_installer(self, *args, dependencies="gtk3 nss libnotify libxss at-spi2-core xdg-utils"):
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
                '    if [[ "$1" == -o ]]; then printf "mock asset" > "$2"; exit 0; fi\n'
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
                       PATH=f"{bin_dir}:{os.environ['PATH']}")
            result = subprocess.run(
                ["bash", str(ROOT / "install.sh"), *args],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=10,
            )
            calls = (home / "sudo-calls").read_text() if (home / "sudo-calls").exists() else ""
            appimage = home / ".local/bin/eva.AppImage"
            return result, calls, appimage.exists()

    def test_auto_arch_uses_appimage_without_sudo(self):
        result, calls, appimage = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(appimage)
        self.assertFalse(calls)

    def test_broken_native_package_refused_without_sudo(self):
        result, calls, appimage = self.run_installer(
            "--package", dependencies="gtk3 http-parser libappindicator-gtk3"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("http-parser", result.stderr)
        self.assertIn("--appimage", result.stderr)
        self.assertFalse(calls)
        self.assertFalse(appimage)

    def test_fixed_native_package_uses_pacman(self):
        result, calls, _ = self.run_installer("--package")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("pacman -U", calls)


if __name__ == "__main__":
    unittest.main()
