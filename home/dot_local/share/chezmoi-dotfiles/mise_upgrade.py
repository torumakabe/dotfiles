# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""mise 管理ツールの一括更新（zsh / PowerShell 共通実装）。

upgrade -> lockfile 再生成 -> sidecar 検証・整理 -> mise install / reshim
-> chezmoi ソース反映 -> git commit & push を一括実行し、
途中の失敗や想定外の mise WARN 発生時は生成物を実行前の状態へ復元する。
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from typing import Iterable, TextIO

LOCKFILE_PLATFORMS: tuple[str, ...] = (
    "linux-x64",
    "linux-arm64",
    "macos-arm64",
    "windows-x64",
    "windows-arm64",
)
SUPPORTED_LOCKFILE_VERSIONS: frozenset[int] = frozenset({3, 4, 5})

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
MINIMUM_RELEASE_AGE_RE = re.compile(
    r"^mise WARN\s+newer \S+ release \S+(?:\s+\(released [^)]+\))?"
    r"\s+ignored by minimum_release_age \([^)]+\); "
    r"latest eligible release is \S+$"
)
RECOVERED_FALLBACK_RE = re.compile(
    r"^mise WARN\s+mise-versions\s+endpoint=\S+\s+repo=\S+\s+tag=\S+"
    r"\s+outcome=\S+\s+status=\S+\s+fallback=true(?:\s+error=.*)?$"
)
UNSUPPORTED_PLATFORM_RE = re.compile(
    r"^mise WARN\s+\S+@\S+ is not available for "
    r"[a-z0-9]+(-[a-z0-9]+)+(, [a-z0-9]+(-[a-z0-9]+)+)*; "
    r"it will not install there$"
)
PENDING_MISSING_RE = re.compile(
    r"^mise WARN\s+missing: [^\s,;]+@[^\s,@;]+(?:,? [^\s,;]+@[^\s,@;]+)*$"
)
PENDING_MISSING_PHASES: frozenset[str] = frozenset({"mise upgrade", "mise lock"})

SAFE_AUBE_PATH_RE = re.compile(r"^locks/[^/\\]+(?:/[^/\\]+)*\Z")


class UpgradeError(RuntimeError):
    """更新処理の中止を表す例外。"""


def normalize_log_line(line: str) -> str:
    return ANSI_ESCAPE_RE.sub("", line).rstrip("\r\n")


def classify_allowed_warning(warning: str) -> str | None:
    if MINIMUM_RELEASE_AGE_RE.fullmatch(warning):
        return "minimum_release_age"
    if RECOVERED_FALLBACK_RE.fullmatch(warning):
        return "recovered_fallback"
    if UNSUPPORTED_PLATFORM_RE.fullmatch(warning):
        return "unsupported_platform"
    return None


def check_warnings(
    lines: Iterable[str],
    phase: str,
    err: TextIO = sys.stderr,
) -> bool:
    blocking = False
    for raw_line in lines:
        warning = normalize_log_line(raw_line)
        if "mise WARN" not in warning:
            continue

        if phase in PENDING_MISSING_PHASES and PENDING_MISSING_RE.fullmatch(warning):
            print(
                f"⚠️ {phase}: 次の mise install で同期します。処理を継続します:",
                file=err,
            )
            print(f"  {warning}", file=err)
            continue

        warning_type = classify_allowed_warning(warning)
        if warning_type == "minimum_release_age":
            print(
                f"⚠️ {phase}: リリース待機期間による保留を検出しました。処理を継続します:",
                file=err,
            )
            print(f"  {warning}", file=err)
        elif warning_type == "unsupported_platform":
            print(
                f"⚠️ {phase}: 未対応プラットフォームのスキップを検出しました。処理を継続します:",
                file=err,
            )
            print(f"  {warning}", file=err)
        elif warning_type == "recovered_fallback":
            print(
                f"⚠️ {phase}: 回復済みのメタデータ取得フォールバックを検出しました。処理を継続します:",
                file=err,
            )
            print(f"  {warning}", file=err)
        else:
            if not blocking:
                print(f"❌ {phase}: 処理を中止する警告を検出しました:", file=err)
            print(f"  {warning}", file=err)
            blocking = True

    return not blocking


def parse_lockfile(lockfile: pathlib.Path) -> dict:
    if not lockfile.is_file():
        raise UpgradeError("lockfile が存在しないか空です")
    text = lockfile.read_text(encoding="utf-8")
    if not text.strip():
        raise UpgradeError("lockfile が存在しないか空です")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise UpgradeError(f"lockfile の TOML 解析に失敗しました: {exc}") from exc
    return data


def validate_lockfile_version(lock_data: dict) -> None:
    version = lock_data.get("lockfile_version")
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version not in SUPPORTED_LOCKFILE_VERSIONS
    ):
        raise UpgradeError(
            "未対応の mise lockfile version です。生成物を復元して更新を中止します"
        )


def validate_sidecar_path(aube_path: str) -> pathlib.PurePosixPath:
    if not isinstance(aube_path, str) or not SAFE_AUBE_PATH_RE.fullmatch(aube_path):
        raise UpgradeError(
            f"lockfile の dependency sidecar path が不正です: {aube_path}"
        )
    parts = aube_path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise UpgradeError(
            f"lockfile の dependency sidecar path が不正です: {aube_path}"
        )
    return pathlib.PurePosixPath(*parts)


def extract_and_validate_sidecar_paths(
    lock_data: dict,
    config_dir: pathlib.Path,
) -> list[str]:
    tools = lock_data.get("tools", {})
    if not isinstance(tools, dict):
        raise UpgradeError("lockfile の tools セクションが不正です")

    aube_paths: list[str] = []
    for tool_entries in tools.values():
        entries = tool_entries if isinstance(tool_entries, list) else [tool_entries]
        for entry in entries:
            if not isinstance(entry, dict) or "aube" not in entry:
                continue
            aube = entry["aube"]
            if not isinstance(aube, dict) or not isinstance(aube.get("path"), str):
                raise UpgradeError(
                    "lockfile の dependency sidecar path をすべて解析できません"
                )
            raw_path = aube["path"]
            rel_path = validate_sidecar_path(raw_path)
            sidecar_dir = config_dir.joinpath(*rel_path.parts)
            for required_file in ("aube-lock.yaml", "package.json"):
                if not (sidecar_dir / required_file).is_file():
                    raise UpgradeError(
                        f"dependency sidecar が不足しています: {raw_path}/{required_file}"
                    )
            aube_paths.append(raw_path)

    return aube_paths


def prune_unreferenced_sidecars(
    locks_dir: pathlib.Path,
    aube_paths: Iterable[str],
) -> None:
    locks_dir.mkdir(parents=True, exist_ok=True)
    referenced = set(aube_paths)

    for package_file in list(locks_dir.rglob("package.json")):
        if not package_file.is_file():
            continue
        rel_dir = package_file.parent.relative_to(locks_dir).as_posix()
        candidate = f"locks/{rel_dir}"
        if candidate not in referenced:
            target = package_file.parent
            shutil.rmtree(target)
            if target.exists():
                raise UpgradeError(
                    f"未参照の dependency sidecar を削除できませんでした: {candidate}"
                )

    directories = sorted(
        (path for path in locks_dir.rglob("*") if path.is_dir()),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    for directory in directories:
        if not any(directory.iterdir()):
            directory.rmdir()

    keep_file = locks_dir / ".keep"
    if not referenced:
        keep_file.write_text("", encoding="utf-8")
    elif keep_file.exists():
        keep_file.unlink()
        if keep_file.exists():
            raise UpgradeError(
                "不要な dependency sidecar の .keep を削除できませんでした"
            )


def backup_artifacts(
    lockfile: pathlib.Path,
    locks_dir: pathlib.Path | None,
    backup_dir: pathlib.Path,
) -> tuple[bool, bool]:
    backup_dir.mkdir(parents=True, exist_ok=True)
    had_lockfile = False
    had_locks_dir = False
    if lockfile.is_file():
        shutil.copy2(lockfile, backup_dir / "mise.lock")
        had_lockfile = True
    if locks_dir is not None and locks_dir.is_dir():
        shutil.copytree(locks_dir, backup_dir / "locks")
        had_locks_dir = True
    return had_lockfile, had_locks_dir


def restore_artifacts(
    lockfile: pathlib.Path,
    locks_dir: pathlib.Path | None,
    backup_dir: pathlib.Path,
    had_lockfile: bool,
    had_locks_dir: bool,
) -> None:
    if lockfile.exists():
        lockfile.unlink()
    if locks_dir is not None and locks_dir.exists():
        shutil.rmtree(locks_dir)
    if had_lockfile:
        lockfile.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_dir / "mise.lock", lockfile)
    if had_locks_dir:
        if locks_dir is None:
            raise UpgradeError("dependency sidecar の復元先が空です")
        shutil.copytree(backup_dir / "locks", locks_dir)


def _run_capture(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: pathlib.Path | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _terminate_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    except OSError:
        pass


def _run_mise_checked(
    args: list[str],
    *,
    phase: str,
    failure_message: str,
    log_path: pathlib.Path,
    env: dict[str, str],
) -> None:
    captured_lines: list[str] = []
    with log_path.open("a", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            ["mise", *args],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        try:
            for line in process.stdout:
                sys.stdout.write(line)
                sys.stdout.flush()
                log_file.write(line)
                captured_lines.append(line)
            exit_code = process.wait()
        except BaseException:
            _terminate_process(process)
            raise
        finally:
            process.stdout.close()

    if exit_code != 0:
        raise UpgradeError(failure_message)

    if not check_warnings(captured_lines, phase):
        raise UpgradeError(
            f"{phase}: 処理を中止する警告を検出したため、後続処理を中止します"
        )


def _chezmoi_source_path(target: pathlib.Path | None = None) -> pathlib.Path | None:
    cmd = ["chezmoi", "source-path"]
    if target is not None:
        cmd.append(str(target))
    result = _run_capture(cmd)
    if result.returncode != 0:
        return None
    output = result.stdout.strip()
    return pathlib.Path(output) if output else None


def run_upgrade() -> int:
    for tool, url in (
        ("gh", "https://cli.github.com/"),
        ("mise", "https://mise.jdx.dev/"),
        ("chezmoi", "https://www.chezmoi.io/"),
        ("git", "https://git-scm.com/"),
    ):
        if shutil.which(tool) is None:
            print(
                f"❌ {tool} が見つかりません。{url} からインストールしてください",
                file=sys.stderr,
            )
            return 1

    token_result = _run_capture(["gh", "auth", "token"])
    token = token_result.stdout.strip()
    if token_result.returncode != 0 or not token:
        print(
            "❌ GitHub 認証が必要です。gh auth login を実行してください",
            file=sys.stderr,
        )
        return 1

    mise_env = os.environ.copy()
    mise_env["NO_COLOR"] = "1"
    mise_env["GITHUB_TOKEN"] = token

    config_dir = pathlib.Path.home() / ".config" / "mise"
    lockfile = config_dir / "mise.lock"
    locks_dir = config_dir / "locks"

    work_dir = pathlib.Path(tempfile.mkdtemp(prefix="mise-upgrade-"))
    log_path = work_dir / "mise.log"
    target_backup = work_dir / "target"
    source_backup = work_dir / "source"

    had_lockfile = False
    had_locks_dir = False
    restore_target = False

    source_lockfile: pathlib.Path | None = None
    source_locks_dir: pathlib.Path | None = None
    had_source_lockfile = False
    had_source_locks_dir = False
    restore_source = False

    try:
        had_lockfile, had_locks_dir = backup_artifacts(
            lockfile, locks_dir, target_backup
        )
        restore_target = True

        print("==> mise upgrade: ツールを最新版に更新...")
        _run_mise_checked(
            ["upgrade"],
            phase="mise upgrade",
            failure_message="mise upgrade に失敗しました",
            log_path=log_path,
            env=mise_env,
        )

        print("==> mise lock: lockfile と dependency sidecar を再生成...")
        if lockfile.exists():
            lockfile.unlink()
        platform_csv = ",".join(LOCKFILE_PLATFORMS)
        _run_mise_checked(
            ["lock", "--global", "--platform", platform_csv, "--bump"],
            phase="mise lock",
            failure_message=(
                "lockfile と dependency sidecar の再生成に失敗しました。"
                "実行ログを確認してください"
            ),
            log_path=log_path,
            env=mise_env,
        )

        lock_data = parse_lockfile(lockfile)
        validate_lockfile_version(lock_data)
        aube_paths = extract_and_validate_sidecar_paths(lock_data, config_dir)
        prune_unreferenced_sidecars(locks_dir, aube_paths)

        print("==> mise install: 再生成した lockfile とローカル環境を同期...")
        _run_mise_checked(
            ["install"],
            phase="mise install",
            failure_message="mise install に失敗しました",
            log_path=log_path,
            env=mise_env,
        )

        missing_result = _run_capture(
            ["mise", "ls", "--global", "--missing"],
            env=mise_env,
        )
        missing_output = (missing_result.stdout + missing_result.stderr).strip()
        if missing_result.returncode != 0 or missing_output:
            with log_path.open("a", encoding="utf-8") as log_file:
                log_file.write(missing_output + "\n")
            raise UpgradeError(
                f"mise install 後の未導入ツールの確認に失敗しました: {missing_output}"
            )

        reshim_result = subprocess.run(["mise", "reshim"], check=False)
        if reshim_result.returncode != 0:
            raise UpgradeError("mise reshim に失敗しました")

        synced_marker = os.environ.get("MISE_UPGRADE_SYNCED_MARKER")
        if synced_marker:
            pathlib.Path(synced_marker).write_text("synced\n", encoding="utf-8")

        source_home = _chezmoi_source_path()
        if source_home is None:
            raise UpgradeError("chezmoi ソースディレクトリを取得できません")
        source_root = source_home.parent

        branch_result = _run_capture(
            ["git", "-C", str(source_root), "rev-parse", "--abbrev-ref", "HEAD"]
        )
        branch = branch_result.stdout.strip()
        if branch_result.returncode != 0 or branch != "main":
            raise UpgradeError(
                f"chezmoi ソースが main ブランチではありません (現在: {branch})。"
                "git checkout main してから再実行してください"
            )

        source_lockfile = _chezmoi_source_path(lockfile)
        if source_lockfile is None:
            raise UpgradeError("mise.lock の chezmoi ソースパスを取得できません")
        source_locks_dir = _chezmoi_source_path(locks_dir)

        had_source_lockfile, had_source_locks_dir = backup_artifacts(
            source_lockfile, source_locks_dir, source_backup
        )
        restore_source = True

        print("==> chezmoi: lockfile と dependency sidecar をソースに反映...")
        if subprocess.run(["chezmoi", "re-add", str(lockfile)], check=False).returncode != 0:
            raise UpgradeError("mise.lock の chezmoi re-add に失敗しました")
        if had_source_locks_dir:
            if (
                subprocess.run(
                    ["chezmoi", "forget", "--force", str(locks_dir)],
                    check=False,
                ).returncode
                != 0
            ):
                raise UpgradeError(
                    "既存 dependency sidecar の chezmoi forget に失敗しました"
                )
        if (
            subprocess.run(
                ["chezmoi", "add", "--exact", str(locks_dir)],
                check=False,
            ).returncode
            != 0
        ):
            raise UpgradeError(
                "dependency sidecar の chezmoi add --exact に失敗しました"
            )
        updated_source_locks_dir = _chezmoi_source_path(locks_dir)
        if updated_source_locks_dir is None:
            raise UpgradeError(
                "更新後の dependency sidecar の chezmoi ソースパスを取得できません"
            )
        source_locks_dir = updated_source_locks_dir

        restore_source = False
        restore_target = False
        shutil.rmtree(work_dir, ignore_errors=True)

        if subprocess.run(["git", "-C", str(source_root), "add", "-A"], check=False).returncode != 0:
            print("❌ git add に失敗しました", file=sys.stderr)
            return 1

        diff_result = subprocess.run(
            ["git", "-C", str(source_root), "diff", "--cached", "--quiet"],
            check=False,
        )
        if diff_result.returncode == 0:
            print("✅ 更新するツールはありませんでした")
            return 0

        if (
            subprocess.run(
                ["git", "-C", str(source_root), "commit", "-m", "chore: upgrade mise tools"],
                check=False,
            ).returncode
            != 0
        ):
            print("❌ git commit に失敗しました", file=sys.stderr)
            return 1

        if subprocess.run(["git", "-C", str(source_root), "push"], check=False).returncode != 0:
            print(
                "❌ git push に失敗しました。コミットは完了しています。手動で push してください",
                file=sys.stderr,
            )
            return 1

        print("✅ mise ツールの更新が完了しました")
        return 0

    except BaseException as exc:
        if restore_source and source_lockfile is not None:
            try:
                _run_capture(["chezmoi", "forget", "--force", str(locks_dir)])
                current_source_locks = _chezmoi_source_path(locks_dir)
                if current_source_locks is not None:
                    source_locks_dir = current_source_locks
                restore_artifacts(
                    source_lockfile,
                    source_locks_dir,
                    source_backup,
                    had_source_lockfile,
                    had_source_locks_dir,
                )
                print(
                    "↩️ chezmoi ソースの lockfile と dependency sidecar を復元しました",
                    file=sys.stderr,
                )
            except Exception as restore_exc:  # noqa: BLE001
                print(
                    f"❌ chezmoi ソースの lockfile と dependency sidecar を復元できませんでした: {restore_exc}",
                    file=sys.stderr,
                )
        if restore_target:
            try:
                restore_artifacts(
                    lockfile,
                    locks_dir,
                    target_backup,
                    had_lockfile,
                    had_locks_dir,
                )
                print(
                    "↩️ lockfile と dependency sidecar を復元しました",
                    file=sys.stderr,
                )
            except Exception as restore_exc:  # noqa: BLE001
                print(
                    f"❌ lockfile と dependency sidecar を復元できませんでした: {restore_exc}",
                    file=sys.stderr,
                )

        if isinstance(exc, SystemExit):
            raise
        if isinstance(exc, KeyboardInterrupt):
            print("❌ 中断されました", file=sys.stderr)
            exit_code = 130
        elif isinstance(exc, UpgradeError):
            print(f"❌ {exc}", file=sys.stderr)
            exit_code = 1
        else:
            print(f"❌ 予期しないエラーが発生しました: {exc}", file=sys.stderr)
            exit_code = 1

        if log_path.exists():
            print(f"実行ログ: {log_path}", file=sys.stderr)
        return exit_code


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:] if argv is None else argv
    if args:
        print("❌ mise-upgrade は追加引数を受け付けません", file=sys.stderr)
        return 2
    return run_upgrade()


if __name__ == "__main__":
    raise SystemExit(main())
