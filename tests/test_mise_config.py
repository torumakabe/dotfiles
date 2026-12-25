"""Verify mise backend configuration and bootstrap behavior stay aligned."""

import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from unittest import mock


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
GIT_ATTRIBUTES_PATH = REPO_ROOT / ".gitattributes"
CONFIG_PATH = REPO_ROOT / "home/dot_config/mise/config.toml.tmpl"
LOCK_PATH = REPO_ROOT / "home/dot_config/mise/private_mise.lock"
MISE_SOURCE_PATH = REPO_ROOT / "home/dot_config/mise"
MISE_UPGRADE_SCRIPT_PATH = (
    REPO_ROOT / "home/dot_local/share/chezmoi-dotfiles/mise_upgrade.py"
)
SYNC_PS1_PATH = REPO_ROOT / "home/run_onchange_after_15-mise-sync-tools.ps1.tmpl"
SYNC_SH_PATH = REPO_ROOT / "home/run_onchange_after_15-mise-sync-tools.sh.tmpl"
SYNC_WINDOWS_PATH_TEMPLATE = (
    REPO_ROOT / "home/.chezmoitemplates/mise-sync-windows-user-path.ps1"
)
BOOTSTRAP_SH_PATH = REPO_ROOT / "home/run_once_before_20-install-mise.sh.tmpl"
ZSHRC_PATH = REPO_ROOT / "home/dot_zshrc.tmpl"
POWERSHELL_PROFILE_PATH = REPO_ROOT / "home/PowerShell_profile.ps1.tmpl"

MISE_LOCK_PLATFORMS = (
    "linux-x64",
    "linux-arm64",
    "macos-arm64",
    "windows-x64",
    "windows-arm64",
)
CARGO_MAKE_EXCLUDED_PLATFORM = ("linux", "arm64")
EXACT_LOCKS_SOURCE_PATTERN = re.compile(
    r"(?:remove_)?(?:external_)?exact_(?:private_)?(?:readonly_)?locks"
)

ALLOWED_WARNING = (
    "mise WARN  newer example-tool release 0.145.0 ignored by "
    "minimum_release_age (24h); latest eligible release is 0.144.6"
)
RECOVERED_FALLBACK_WARNING = (
    "mise WARN  mise-versions endpoint=github_release repo=sigstore/cosign "
    "tag=v3.1.2 outcome=failed status=502 fallback=true "
    'error="HTTP status server error (502 Bad Gateway): Failed to fetch GitHub release"'
)
WARNING_CASES = (
    ("allowed-minimum-release-age", f"{ALLOWED_WARNING}\n", True),
    (
        "allowed-minimum-release-age-with-ansi",
        f"\x1b[33m{ALLOWED_WARNING}\x1b[0m\n",
        True,
    ),
    (
        "allowed-recovered-fallback",
        f"{RECOVERED_FALLBACK_WARNING}\n",
        True,
    ),
    (
        "fallback-false",
        f"{RECOVERED_FALLBACK_WARNING.replace('fallback=true', 'fallback=false')}\n",
        False,
    ),
    (
        "fallback-missing",
        "mise WARN  mise-versions endpoint=github_release repo=sigstore/cosign "
        "tag=v3.1.2 outcome=failed status=502\n",
        False,
    ),
    (
        "fallback-from-unknown-component",
        "mise WARN  plugin-cache endpoint=github_release repo=sigstore/cosign "
        "tag=v3.1.2 outcome=failed status=502 fallback=true\n",
        False,
    ),
    ("unknown", "mise WARN failed to verify tool metadata\n", False),
    (
        "allowed-and-unknown",
        f"{ALLOWED_WARNING}\nmise WARN failed to verify tool metadata\n",
        False,
    ),
    (
        "extended-allowed-warning",
        f"{ALLOWED_WARNING}; checksum verification failed\n",
        False,
    ),
)


def _tool_alias(config: str, tool: str) -> str:
    match = re.search(
        rf"(?ms)^\[tool_alias\]\s*$.*?^{re.escape(tool)}\s*=\s*\"([^\"]+)\"\s*$",
        config,
    )
    if match is None:
        raise AssertionError(f"Missing [tool_alias] entry for {tool}")
    return match.group(1)


def _config_toml(config: str) -> dict:
    """chezmoi のテンプレート行を除いた config.toml.tmpl を TOML として読む。"""
    stripped = re.sub(r"(?m)^\{\{.*\}\}[ \t]*$\n?", "", config)
    return tomllib.loads(stripped)


def _lockfile_platforms(config: str) -> list[str]:
    settings = _config_toml(config).get("settings", {})
    if "lockfile_platforms" not in settings:
        raise AssertionError("[settings] に lockfile_platforms がありません")
    return settings["lockfile_platforms"]


def _run_chezmoi(
    args: list[str],
    *,
    chezmoi: str = "chezmoi",
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as temp_dir:
        root = pathlib.Path(temp_dir)
        return subprocess.run(
            [
                chezmoi,
                "--source",
                str(REPO_ROOT),
                "--config",
                str(root / "chezmoi.toml"),
                "--cache",
                str(root / "cache"),
                "--persistent-state",
                str(root / "chezmoistate.boltdb"),
                *args,
            ],
            check=check,
            capture_output=True,
            encoding="utf-8",
        )


def _load_mise_upgrade_module():
    spec = importlib.util.spec_from_file_location(
        "mise_upgrade", MISE_UPGRADE_SCRIPT_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MiseConfigTests(unittest.TestCase):
    def test_mise_bootstrap_excludes_known_vulnerable_release(self) -> None:
        bootstrap_script = BOOTSTRAP_SH_PATH.read_text(encoding="utf-8")
        version_match = re.search(
            r'^MISE_VERSION="v(\d+)\.(\d+)\.(\d+)"$',
            bootstrap_script,
            re.MULTILINE,
        )

        self.assertIsNotNone(version_match)
        version = tuple(int(part) for part in version_match.groups())
        self.assertGreaterEqual(version, (2026, 7, 14), "GHSA-g74g-rg72-j2p3")

    def test_mise_bootstrap_renders_cleanly_for_unix_platforms(self) -> None:
        chezmoi = shutil.which("chezmoi")
        bash = shutil.which("bash")
        shellcheck = shutil.which("shellcheck")
        if chezmoi is None or bash is None or shellcheck is None:
            self.skipTest("chezmoi, bash, and shellcheck are required")

        for os_name, arch in (("darwin", "arm64"), ("linux", "amd64")):
            with self.subTest(os=os_name, arch=arch):
                rendered = _run_chezmoi(
                    [
                        "execute-template",
                        "--override-data",
                        json.dumps({"chezmoi": {"os": os_name, "arch": arch}}),
                        "--file",
                        str(BOOTSTRAP_SH_PATH),
                    ],
                    chezmoi=chezmoi,
                )
                self.assertEqual(rendered.returncode, 0, rendered.stderr)
                rendered_script = (
                    rendered.stdout.replace("\r\n", "\n").replace("\r", "\n")
                ).encode("utf-8")

                syntax = subprocess.run(
                    [bash, "-n"],
                    input=rendered_script,
                    check=False,
                    capture_output=True,
                )
                self.assertEqual(
                    syntax.returncode,
                    0,
                    syntax.stderr.decode("utf-8", errors="replace"),
                )

                lint = subprocess.run(
                    [shellcheck, "-s", "bash", "-"],
                    input=rendered_script,
                    check=False,
                    capture_output=True,
                )
                self.assertEqual(
                    lint.returncode,
                    0,
                    (lint.stdout + lint.stderr).decode("utf-8", errors="replace"),
                )

    def test_dotnet_alias_matches_lock_backend(self) -> None:
        config = CONFIG_PATH.read_text(encoding="utf-8")
        lock = tomllib.loads(LOCK_PATH.read_text(encoding="utf-8"))

        dotnet_entries = lock["tools"]["dotnet"]
        self.assertEqual(len(dotnet_entries), 1)
        self.assertEqual(_tool_alias(config, "dotnet"), dotnet_entries[0]["backend"])

    def test_lockfile_sidecars_are_complete_and_exact(self) -> None:
        chezmoi = shutil.which("chezmoi")
        if chezmoi is None:
            self.skipTest("chezmoi is required for sidecar source mapping tests")

        lock = tomllib.loads(LOCK_PATH.read_text(encoding="utf-8"))
        referenced_sidecars: set[pathlib.PurePosixPath] = set()

        for tool_entries in lock["tools"].values():
            entries = tool_entries if isinstance(tool_entries, list) else [tool_entries]
            for entry in entries:
                aube = entry.get("aube")
                if aube is None:
                    continue
                relative_path = pathlib.PurePosixPath(aube["path"])
                self.assertFalse(relative_path.is_absolute())
                self.assertEqual(relative_path.parts[0], "locks")
                self.assertNotIn("..", relative_path.parts)
                referenced_sidecars.add(
                    pathlib.PurePosixPath(*relative_path.parts[1:])
                )

        source_roots = [
            path
            for path in MISE_SOURCE_PATH.iterdir()
            if path.is_dir()
            and EXACT_LOCKS_SOURCE_PATTERN.fullmatch(path.name)
        ]
        self.assertEqual(len(source_roots), 1)
        source_root = source_roots[0]
        nested_directories = [
            path for path in source_root.rglob("*") if path.is_dir()
        ]
        self.assertTrue(nested_directories)
        for directory in nested_directories:
            with self.subTest(directory=directory.relative_to(source_root)):
                self.assertTrue(directory.name.startswith("exact_"))
        package_files = [
            path for path in source_root.rglob("*") if path.name.endswith("package.json")
        ]
        aube_files = [
            path for path in source_root.rglob("*") if path.name.endswith("aube-lock.yaml")
        ]
        self.assertEqual(len(package_files), len(aube_files))

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = pathlib.Path(temp_dir)
            destination_dir = temp_root / "dest"
            destination_dir.mkdir()
            target_root = destination_dir / ".config/mise/locks"
            chezmoi_args = [
                chezmoi,
                "--config",
                str(temp_root / "chezmoi.toml"),
                "--cache",
                str(temp_root / "cache"),
                "--persistent-state",
                str(temp_root / "chezmoistate.boltdb"),
                "--source",
                str(REPO_ROOT),
                "--destination",
                str(destination_dir),
            ]
            managed_sidecars: set[pathlib.PurePosixPath] = set()
            for source_file in package_files:
                target = subprocess.run(
                    chezmoi_args + ["target-path", str(source_file)],
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                target_parent = pathlib.Path(target).parent
                managed_sidecars.add(
                    pathlib.PurePosixPath(
                        *target_parent.relative_to(target_root).parts
                    )
                )
                matching_aube = []
                for path in aube_files:
                    aube_target = subprocess.run(
                        chezmoi_args + ["target-path", str(path)],
                        check=True,
                        capture_output=True,
                        text=True,
                    ).stdout.strip()
                    if aube_target and pathlib.Path(aube_target) == (
                        target_parent / "aube-lock.yaml"
                    ):
                        matching_aube.append(path)
                self.assertEqual(
                    len(matching_aube),
                    1,
                    f"missing aube-lock.yaml beside "
                    f"{target_parent / 'package.json'}",
                )

        self.assertEqual(managed_sidecars, referenced_sidecars)

    def test_mise_lock_artifacts_disable_git_text_conversion(self) -> None:
        git = shutil.which("git")
        if git is None:
            self.skipTest("git is required for attribute tests")

        self.assertTrue(GIT_ATTRIBUTES_PATH.is_file())
        artifact_paths = [LOCK_PATH.relative_to(REPO_ROOT).as_posix()]
        artifact_paths.extend(
            path.relative_to(REPO_ROOT).as_posix()
            for path in MISE_SOURCE_PATH.rglob("*")
            if path.is_file()
            and "locks" in path.relative_to(MISE_SOURCE_PATH).parts[0]
        )
        artifact_paths.append(
            "home/dot_config/mise/exact_private_locks/"
            "exact_example/exact_1/package.json"
        )
        self.assertGreater(len(artifact_paths), 1)
        for relative_path in artifact_paths:
            with self.subTest(path=relative_path):
                result = subprocess.run(
                    [git, "check-attr", "text", "--", relative_path],
                    cwd=REPO_ROOT,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    result.stdout.strip(),
                    f"{relative_path}: text: unset",
                )

    def test_windows_lock_sync_persists_direct_bin_paths_without_shims(self) -> None:
        """撤去単位: Windows の direct mise bin PATH 同期。

        撤去条件は `.github/copilot-instructions.md` の「GitHub Copilot sandbox の
        Windows mise shim 回避」に従う。条件が整ったら、このテストと
        User PATH 同期、state file 管理をまとめて削除する。
        """
        sync_helper = SYNC_WINDOWS_PATH_TEMPLATE.read_text(encoding="utf-8")
        sync_script = SYNC_PS1_PATH.read_text(encoding="utf-8")
        profile_script = POWERSHELL_PROFILE_PATH.read_text(encoding="utf-8")

        self.assertIn("function Sync-MiseWindowsUserPath", sync_helper)
        self.assertIn("& $MiseExecutable bin-paths", sync_helper)
        self.assertIn("[Microsoft.Win32.Registry]::CurrentUser", sync_helper)
        self.assertIn("$key.SetValue('Path'", sync_helper)
        self.assertIn("mise-windows-user-paths.txt", sync_helper)
        self.assertIn("mise\\shims", sync_helper)
        self.assertIn("$normalizedBinPaths", sync_helper)
        self.assertIn("DoNotExpandEnvironmentNames", sync_helper)
        self.assertIn("RegistryValueKind", sync_helper)
        self.assertIn("Publish-EnvironmentChange", sync_helper)
        self.assertIn("Test-MiseManagedPath", sync_helper)
        self.assertIn("30000 characters", sync_helper)

        include_directive = (
            '{{ include ".chezmoitemplates/mise-sync-windows-user-path.ps1" }}'
        )
        self.assertIn(include_directive, sync_script)
        self.assertIn("Sync-MiseWindowsUserPath -MiseExecutable $miseExe", sync_script)
        self.assertIn(include_directive, profile_script)
        self.assertIn(
            "Sync-MiseWindowsUserPath -MiseExecutable $miseExe",
            profile_script,
        )

    def test_mise_warning_cases(self) -> None:
        mise_upgrade = _load_mise_upgrade_module()
        unsupported = (
            "mise WARN  cargo-make@0.37.24 is not available for linux-arm64; "
            "it will not install there"
        )
        cases = (
            *WARNING_CASES,
            ("allowed-unsupported-platform", f"{unsupported}\n", True),
            (
                "allowed-unsupported-multi-platform",
                unsupported.replace("cargo-make@0.37.24", "apko@0.30.0").replace(
                    "linux-arm64", "windows-arm64, windows-x64"
                )
                + "\n",
                True,
            ),
            (
                "extended-unsupported-platform",
                f"{unsupported}; checksum verification failed\n",
                False,
            ),
        )
        for name, log, allowed in cases:
            with self.subTest(name=name):
                stderr = io.StringIO()
                ok = mise_upgrade.check_warnings(
                    log.splitlines(keepends=True), "mise upgrade", err=stderr
                )
                output = stderr.getvalue()
                self.assertEqual(ok, allowed)
                if allowed:
                    self.assertIn("処理を継続します", output)
                    if "recovered-fallback" in name:
                        self.assertIn("回復済み", output)
                    elif "unsupported" in name:
                        self.assertIn("未対応プラットフォーム", output)
                    else:
                        self.assertIn("リリース待機期間", output)
                else:
                    self.assertIn("処理を中止する警告", output)
                if name == "allowed-minimum-release-age-with-ansi":
                    self.assertNotIn("\x1b", output)

    def test_pending_missing_warning_is_deferred_until_install(self) -> None:
        mise_upgrade = _load_mise_upgrade_module()
        for warning in (
            "mise WARN missing: uv@0.11.30\n",
            "mise WARN  missing: yq@4.55.1, npm:@scope/tool@1.2.3\n",
        ):
            for phase, allowed in (
                ("mise upgrade", True),
                ("mise lock", True),
                ("mise install", False),
            ):
                with self.subTest(warning=warning.strip(), phase=phase):
                    stderr = io.StringIO()
                    ok = mise_upgrade.check_warnings(
                        [warning], phase, err=stderr
                    )
                    output = stderr.getvalue()
                    self.assertEqual(ok, allowed)
                    if allowed:
                        self.assertIn("次の mise install で同期します", output)
                    else:
                        self.assertIn("処理を中止する警告", output)

        stderr = io.StringIO()
        self.assertFalse(
            mise_upgrade.check_warnings(
                ["mise WARN  missing: yq@4.55.1; checksum verification failed\n"],
                "mise upgrade",
                err=stderr,
            )
        )

    def test_rejects_unsafe_sidecar_paths(self) -> None:
        mise_upgrade = _load_mise_upgrade_module()
        for aube_path in (
            r"locks/example\evil/1",
            "locks/../evil",
            "locks/example/",
            "other/example/1",
        ):
            with self.subTest(aube_path=aube_path):
                with tempfile.TemporaryDirectory() as temp_dir:
                    config_dir = pathlib.Path(temp_dir)
                    lock_data = {
                        "lockfile_version": 5,
                        "tools": {
                            "npm:example": [
                                {"aube": {"path": aube_path, "digest": "sha256:test"}}
                            ]
                        },
                    }
                    with self.assertRaises(mise_upgrade.UpgradeError) as ctx:
                        mise_upgrade.extract_and_validate_sidecar_paths(
                            lock_data, config_dir
                        )
                    self.assertIn(
                        "dependency sidecar path が不正です",
                        str(ctx.exception),
                    )

    def test_prune_unreferenced_sidecars_and_keep_file(self) -> None:
        mise_upgrade = _load_mise_upgrade_module()
        with tempfile.TemporaryDirectory() as temp_dir:
            locks_dir = pathlib.Path(temp_dir) / "locks"
            kept = locks_dir / "npm-typescript" / "7.1.2"
            stale = locks_dir / "npm-old" / "1.0.0"
            for directory in (kept, stale):
                directory.mkdir(parents=True)
                (directory / "package.json").write_text("{}", encoding="utf-8")
                (directory / "aube-lock.yaml").write_text("", encoding="utf-8")
            (locks_dir / ".keep").write_text("", encoding="utf-8")

            mise_upgrade.prune_unreferenced_sidecars(
                locks_dir, ["locks/npm-typescript/7.1.2"]
            )
            self.assertTrue(kept.is_dir())
            self.assertFalse(stale.exists())
            self.assertFalse((locks_dir / "npm-old").exists())
            self.assertFalse((locks_dir / ".keep").exists())

            mise_upgrade.prune_unreferenced_sidecars(locks_dir, [])
            self.assertFalse(kept.exists())
            self.assertTrue((locks_dir / ".keep").is_file())

    def test_mise_lock_platform_contract_stays_aligned(self) -> None:
        config = CONFIG_PATH.read_text(encoding="utf-8")
        mise_upgrade = _load_mise_upgrade_module()

        platforms = _lockfile_platforms(config)
        self.assertEqual(platforms, list(MISE_LOCK_PLATFORMS))
        self.assertEqual(list(mise_upgrade.LOCKFILE_PLATFORMS), platforms)

    def test_mise_shims_are_disabled_only_in_windows_config(self) -> None:
        chezmoi = shutil.which("chezmoi")
        if chezmoi is None:
            self.skipTest("chezmoi is required to render the platform config")

        rendered_settings: dict[str, dict] = {}
        for os_name in ("windows", "darwin"):
            with self.subTest(os=os_name):
                rendered = _run_chezmoi(
                    [
                        "execute-template",
                        "--override-data",
                        json.dumps(
                            {"chezmoi": {"os": os_name, "arch": "arm64"}}
                        ),
                        "--file",
                        str(CONFIG_PATH),
                    ],
                    chezmoi=chezmoi,
                )
                self.assertEqual(rendered.returncode, 0, rendered.stderr)
                rendered_settings[os_name] = tomllib.loads(rendered.stdout).get(
                    "settings", {}
                )

        self.assertIs(rendered_settings["windows"].get("activate_shims"), False)
        self.assertNotIn("activate_shims", rendered_settings["darwin"])

    def test_mise_upgrade_syncs_local_tools_after_lock(self) -> None:
        zshrc = ZSHRC_PATH.read_text(encoding="utf-8")
        profile = POWERSHELL_PROFILE_PATH.read_text(encoding="utf-8")
        script = MISE_UPGRADE_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn("mise_upgrade.py", zshrc)
        self.assertIn("uv run --no-project --script", zshrc)
        self.assertIn("mise_upgrade.py", profile)
        self.assertIn("uv run --no-project --script", profile)

        lock_idx = script.index('phase="mise lock"')
        install_idx = script.index('phase="mise install"')
        reshim_idx = script.index('["mise", "reshim"]')
        marker_idx = script.index("MISE_UPGRADE_SYNCED_MARKER")
        readd_idx = script.index('["chezmoi", "re-add", str(lockfile)]')
        self.assertLess(lock_idx, install_idx)
        self.assertLess(install_idx, reshim_idx)
        self.assertLess(reshim_idx, marker_idx)
        self.assertLess(marker_idx, readd_idx)
        self.assertIn("MISE_UPGRADE_SYNCED_MARKER", profile)

    def test_run_upgrade_rolls_back_on_unexpected_error_and_interrupt(self) -> None:
        mise_upgrade = _load_mise_upgrade_module()

        for exc, expected_code in (
            (OSError("simulated disk error"), 1),
            (KeyboardInterrupt(), 130),
        ):
            with self.subTest(exc=type(exc).__name__):
                with tempfile.TemporaryDirectory() as temp_dir:
                    fake_home = pathlib.Path(temp_dir)
                    config_dir = fake_home / ".config" / "mise"
                    locks_dir = config_dir / "locks" / "npm-example" / "1.0.0"
                    locks_dir.mkdir(parents=True)
                    lockfile = config_dir / "mise.lock"
                    lockfile.write_text('lockfile_version = 5\n', encoding="utf-8")
                    (locks_dir / "package.json").write_text("{}", encoding="utf-8")
                    (locks_dir / "aube-lock.yaml").write_text("ok", encoding="utf-8")

                    def fake_run_mise_checked(args, **_kwargs):
                        if args == ["upgrade"]:
                            lockfile.write_text("corrupted", encoding="utf-8")
                            (locks_dir / "package.json").unlink()
                            raise exc

                    token_ok = subprocess.CompletedProcess(
                        ["gh", "auth", "token"], 0, stdout="dummy-token\n", stderr=""
                    )
                    stderr = io.StringIO()
                    with (
                        mock.patch.object(mise_upgrade.shutil, "which", return_value="/bin/true"),
                        mock.patch.object(mise_upgrade, "_run_capture", return_value=token_ok),
                        mock.patch.object(mise_upgrade, "_run_mise_checked", side_effect=fake_run_mise_checked),
                        mock.patch.object(mise_upgrade.pathlib.Path, "home", return_value=fake_home),
                        mock.patch.object(mise_upgrade.sys, "stderr", stderr),
                        mock.patch.object(mise_upgrade.sys, "stdout", io.StringIO()),
                    ):
                        code = mise_upgrade.run_upgrade()

                    self.assertEqual(code, expected_code)
                    self.assertEqual(
                        lockfile.read_text(encoding="utf-8"),
                        'lockfile_version = 5\n',
                    )
                    self.assertTrue((locks_dir / "package.json").is_file())
                    self.assertIn("復元しました", stderr.getvalue())

    def test_mise_sync_sh_uses_mise_managed_uv_without_breaking_gh(self) -> None:
        if os.name == "nt":
            self.skipTest("POSIX shell execution test")
        chezmoi = shutil.which("chezmoi")
        bash = shutil.which("bash")
        if chezmoi is None or bash is None:
            self.skipTest("chezmoi and bash are required")

        rendered = _run_chezmoi(
            [
                "execute-template",
                "--override-data",
                json.dumps(
                    {
                        "chezmoi": {"os": "linux", "arch": "amd64"},
                        "devcontainer": False,
                        "codespaces": False,
                    }
                ),
                "--file",
                str(SYNC_SH_PATH),
            ],
            chezmoi=chezmoi,
        )
        self.assertEqual(rendered.returncode, 0, rendered.stderr)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            fake_home = root / "home"
            local_bin = fake_home / ".local" / "bin"
            shims_dir = fake_home / ".local" / "share" / "mise" / "shims"
            mise_uv_dir = fake_home / ".local" / "share" / "mise" / "installs" / "uv" / "0.14.0"
            sys_bin = root / "sysbin"
            legacy_ty_dir = fake_home / ".local" / "share" / "uv" / "tools" / "ty"
            for directory in (local_bin, shims_dir, mise_uv_dir, sys_bin, legacy_ty_dir):
                directory.mkdir(parents=True)

            log_file = root / "calls.log"
            mise_uv = mise_uv_dir / "uv"

            def write_executable(path: pathlib.Path, content: str) -> None:
                path.write_text(content, encoding="utf-8")
                path.chmod(0o755)

            write_executable(
                local_bin / "mise",
                "#!/bin/sh\n"
                f'printf "mise:%s:token=%s\\n" "$*" "${{MISE_GITHUB_TOKEN:-}}" >> "{log_file}"\n'
                'if [ "$1" = "which" ] && [ "$2" = "uv" ]; then\n'
                f'  printf "%s\\n" "{mise_uv}"\n'
                "  exit 0\n"
                "fi\n"
                "exit 0\n",
            )
            write_executable(
                local_bin / "uv",
                "#!/bin/sh\n"
                f'printf "legacy-uv:%s\\n" "$*" >> "{log_file}"\n'
                'echo "unknown field system-certs" >&2\n'
                "exit 1\n",
            )
            write_executable(
                mise_uv,
                "#!/bin/sh\n"
                f'printf "mise-uv:%s\\n" "$*" >> "{log_file}"\n'
                "exit 0\n",
            )
            write_executable(
                shims_dir / "gh",
                "#!/bin/sh\n"
                f'printf "shim-gh:%s\\n" "$*" >> "{log_file}"\n'
                "exit 1\n",
            )
            write_executable(
                sys_bin / "gh",
                "#!/bin/sh\n"
                f'printf "sys-gh:%s\\n" "$*" >> "{log_file}"\n'
                'if [ "$1" = "auth" ] && [ "$2" = "token" ]; then\n'
                '  printf "dummy-gh-token\\n"\n'
                "  exit 0\n"
                "fi\n"
                "exit 1\n",
            )

            script_path = root / "15-mise-sync-tools.sh"
            script_path.write_text(rendered.stdout, encoding="utf-8")

            env = {
                "HOME": str(fake_home),
                "XDG_DATA_HOME": str(fake_home / ".local" / "share"),
                "PATH": f"{sys_bin}:/usr/bin:/bin",
            }
            result = subprocess.run(
                [bash, str(script_path)],
                check=False,
                capture_output=True,
                encoding="utf-8",
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            calls = log_file.read_text(encoding="utf-8").splitlines()
            self.assertIn("sys-gh:auth token", calls)
            self.assertIn("mise:install --yes:token=dummy-gh-token", calls)
            self.assertIn("mise-uv:tool uninstall ty", calls)
            self.assertFalse(any(line.startswith("legacy-uv:") for line in calls), calls)
            self.assertFalse(any(line.startswith("shim-gh:") for line in calls), calls)

    def test_mise_sync_ps1_resolves_mise_managed_uv(self) -> None:
        sync_ps1 = SYNC_PS1_PATH.read_text(encoding="utf-8")

        self.assertIn("& $miseExe which uv", sync_ps1)
        self.assertIn("& $uvExe tool uninstall ty", sync_ps1)
        self.assertNotIn("& uv tool uninstall ty", sync_ps1)

    def test_cargo_make_linux_arm64_constraint_stays_aligned(self) -> None:
        config = CONFIG_PATH.read_text(encoding="utf-8")

        cargo_make_block = re.search(
            r'{{ if not \(and \(eq \.chezmoi\.os "([^"]+)"\) '
            r'\(eq \.chezmoi\.arch "([^"]+)"\)\) -}}\s*'
            r"# [^\n]*\s*cargo-make = \"latest\"\s*{{ end -}}",
            config,
        )
        self.assertIsNotNone(cargo_make_block)
        self.assertEqual(cargo_make_block.groups(), CARGO_MAKE_EXCLUDED_PLATFORM)

if __name__ == "__main__":
    unittest.main()
