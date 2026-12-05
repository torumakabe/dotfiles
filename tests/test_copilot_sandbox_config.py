"""Guard static GitHub Copilot sandbox configuration contracts."""

import pathlib
import re
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCE_ROOT = REPO_ROOT / "home"
POSIX_SCRIPT_PATH = SOURCE_ROOT / "run_after_35-configure-copilot-sandbox.sh.tmpl"
POWERSHELL_SCRIPT_PATH = (
    SOURCE_ROOT / "run_after_35-configure-copilot-sandbox.ps1.tmpl"
)
class CopilotSandboxPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.posix = POSIX_SCRIPT_PATH.read_text(encoding="utf-8")
        cls.powershell = POWERSHELL_SCRIPT_PATH.read_text(encoding="utf-8")

    def test_platform_scripts_share_policy_version(self) -> None:
        version_pattern = r"(?m)^# Copilot sandbox policy version: (\d+)$"
        posix_version = re.findall(version_pattern, self.posix)
        powershell_version = re.findall(version_pattern, self.powershell)
        self.assertEqual(len(posix_version), 1)
        self.assertEqual(posix_version, powershell_version)

if __name__ == "__main__":
    unittest.main()
