"""Guard the pinned, checksum-verified installers on Unix platforms.

Codespaces / Dev Container base images ship /usr/local/bin/copilot, which is
never refreshed by `copilot update`. Gating the official installer on
`command -v copilot` therefore pins an old CLI, so the gate must test the
repo-managed binary at ~/.local/bin/copilot instead.
"""
import pathlib
import re
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
BOOTSTRAP_PATH = REPO_ROOT / "home/run_once_before_10-install-packages.sh.tmpl"
COPILOT_PATH = REPO_ROOT / "home/run_once_before_15-install-copilot-cli.sh.tmpl"
TOOLS_PATH = REPO_ROOT / "home/run_once_after_30-install-tools.sh.tmpl"
SHELL_SETUP_PATH = REPO_ROOT / "home/run_once_after_10-setup-shell.sh.tmpl"

COPILOT_ASSETS = {
    "Linux:x86_64": "copilot-linux-x64.tar.gz",
    "Linux:aarch64|Linux:arm64": "copilot-linux-arm64.tar.gz",
    "Darwin:arm64": "copilot-darwin-arm64.tar.gz",
}
RUSTUP_TARGETS = {
    "Linux-x86_64": "x86_64-unknown-linux-gnu",
    "Linux-aarch64|Linux-arm64": "aarch64-unknown-linux-gnu",
    "Darwin-arm64": "aarch64-apple-darwin",
}


def _case_block(source: str, version_variable: str) -> str:
    start = source.index(f'{version_variable}="')
    end = source.index("esac", start)
    return source[start:end]


def _parse_archives(block: str) -> dict[str, str]:
    return {
        arch: asset
        for arch, asset in re.findall(
            r'^\s*([A-Za-z0-9_|:-]+)\)\s*'
            r'\n\s*\w+_(?:archive|target)="([^"]+)"'
            r'\n\s*expected_sha256="[0-9a-f]{64}"',
            block,
            re.MULTILINE,
        )
    }


def _parse_checksum_arches(block: str) -> list[str]:
    return re.findall(
        r'^\s*([A-Za-z0-9_|-]+)\)\s*expected_sha256="[0-9a-f]{64}"',
        block,
        re.MULTILINE,
    )


class CopilotCliInstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bootstrap = BOOTSTRAP_PATH.read_text(encoding="utf-8")
        cls.copilot = COPILOT_PATH.read_text(encoding="utf-8")
        cls.tools = TOOLS_PATH.read_text(encoding="utf-8")
        cls.shell_setup = SHELL_SETUP_PATH.read_text(encoding="utf-8")

    def test_copilot_uses_pinned_verified_release(self) -> None:
        self.assertIn("if is_user_local_copilot; then", self.copilot)
        self.assertNotRegex(self.copilot, r"(?m)^[^#\n]*command -v copilot")
        block = _case_block(self.copilot, "COPILOT_VERSION")
        self.assertEqual(_parse_archives(block), COPILOT_ASSETS)
        self.assertIn(
            '"https://github.com/github/copilot-cli/releases/download/'
            'v${COPILOT_VERSION}/${copilot_archive}"',
            self.copilot,
        )
        self.assertLess(
            self.copilot.index('actual_sha256="$(sha256_file "${archive_path}")"'),
            self.copilot.index('tar -xzf "${archive_path}"'),
        )
        self.assertLess(
            self.copilot.index('"${staged_path}" --version'),
            self.copilot.index('mv -f "${staged_path}" "${COPILOT_BIN}"'),
        )

    def test_azure_cli_uses_verified_microsoft_repository(self) -> None:
        self.assertNotIn("InstallAzureCLIDeb", self.bootstrap)
        self.assertIn(
            'expected_fingerprint="BC528686B50D79E339D3721CEB3E94ADBE1229CF"',
            self.bootstrap,
        )
        self.assertIn("signed-by=/etc/apt/keyrings/microsoft.gpg", self.bootstrap)
        self.assertIn(
            'GNUPGHOME="${microsoft_key_home}" gpg --batch --export '
            '"${expected_fingerprint}"',
            self.bootstrap,
        )
        self.assertNotIn("gpg --batch --yes --dearmor", self.bootstrap)
        self.assertIn(
            '[ "${exported_fingerprints}" != "${expected_fingerprint}" ]',
            self.bootstrap,
        )
        self.assertLess(
            self.bootstrap.index("fingerprint verification failed"),
            self.bootstrap.index("sudo apt-get install -y -qq azure-cli"),
        )

    def test_azd_uses_pinned_verified_release(self) -> None:
        self.assertNotIn("aka.ms/install-azd.sh", self.bootstrap)
        azd_block = _case_block(self.bootstrap, "AZD_VERSION")
        self.assertEqual(_parse_checksum_arches(azd_block), ["amd64", "arm64"])
        self.assertIn(
            '"https://github.com/Azure/azure-dev/releases/download/'
            'azure-dev-cli_${AZD_VERSION}/'
            'azd_${AZD_VERSION}_$(dpkg --print-architecture).deb"',
            self.bootstrap,
        )
        self.assertLess(
            self.bootstrap.index('actual_sha256="$(sha256_file "${azd_deb}")"'),
            self.bootstrap.index('sudo apt-get install -y -qq "${azd_deb}"'),
        )

    def test_rustup_uses_pinned_verified_binary(self) -> None:
        self.assertNotIn("sh.rustup.rs", self.bootstrap)
        rustup_block = _case_block(self.bootstrap, "RUSTUP_VERSION")
        self.assertEqual(
            _parse_archives(rustup_block),
            RUSTUP_TARGETS,
        )
        self.assertIn(
            '"https://static.rust-lang.org/rustup/archive/${RUSTUP_VERSION}/'
            '${rustup_target}/rustup-init"',
            self.bootstrap,
        )
        self.assertLess(
            self.bootstrap.index('actual_sha256="$(sha256_file "${rustup_init}")"'),
            self.bootstrap.index('"${rustup_init}" -y --no-modify-path'),
        )

    def test_shell_git_dependencies_use_verified_commits(self) -> None:
        self.assertIsNotNone(
            re.search(
                r'^ZSH_COMPLETIONS_TAG="[^"\r\n]+"$',
                self.shell_setup,
                re.MULTILINE,
            )
        )
        self.assertNotIn("git clone --branch", self.shell_setup)
        for dependency in ("OH_MY_ZSH", "ZSH_COMPLETIONS"):
            with self.subTest(dependency=dependency):
                self.assertIsNotNone(
                    re.search(
                        rf'^{dependency}_COMMIT="[0-9a-f]{{40}}"$',
                        self.shell_setup,
                        re.MULTILINE,
                    )
                )
                self.assertIn(
                    f'fetch --depth=1 origin "${{{dependency}_COMMIT}}"',
                    self.shell_setup,
                )
                self.assertIn(
                    f'rev-parse HEAD)" != "${{{dependency}_COMMIT}}"',
                    self.shell_setup,
                )


if __name__ == "__main__":
    unittest.main()
