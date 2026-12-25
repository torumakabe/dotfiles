# Architecture Guide

現在の構成を説明する。設計判断は [ADR 一覧](adr/INDEX.md)、運用手順は [`operations.md`](operations.md) を参照。

## ディレクトリ構造

```text
home/                           ← chezmoi source
├── .chezmoi.toml.tmpl          ← 共通 flag・変数定義
├── .chezmoiignore              ← 条件付き除外
├── dot_gitconfig*.tmpl         ← Git 設定
├── dot_zshrc.tmpl              ← 対話 zsh
├── dot_profile.tmpl            ← POSIX 互換の共通 env（PATH, brew shellenv, mise shims）
├── dot_{zprofile,zshenv,bash_profile,bashrc}.tmpl ← 全て ~/.profile を source
├── dot_local/bin/executable_gitleaks-pre-commit          ← gitleaks (設定ベースフック経由)
├── dot_config/mise/{config.toml.tmpl,private_mise.lock,exact_locks/}
├── PowerShell_profile.ps1.tmpl
├── private_dot_copilot/        ← ~/.copilot/ 配下（instructions は ../.copilot/ を include、lsp, mcp）
└── run_once_{before,after}_*   ← bootstrap スクリプト
.copilot/copilot-instructions.md ← ユーザーレベル指示の本体（クラウドの dotfiles 同期でも読み込む）
.devcontainer/devcontainer.json  ← このリポジトリを開発する Dev Container の構成
reference/windows/configuration.dsc.yaml  ← WinGet DSC（参照専用）
```

## 主要な決定事項

- 設定配布 `chezmoi` / ツール版管理 `mise` / Python 実行 `uv`
- Git の環境差分は `includeIf`、コミット署名は 1Password SSH エージェント（コンテナ系は自動無効化）
- GitHub Copilot CLI local sandbox は環境別の初期値を user-level settings へ設定し、OS 別 backend で shell と filesystem policy を適用
- `gitleaks` 付き pre-commit を設定ベースフック（ADR-046）で配布

## GitHub Copilot CLI local sandbox

GitHub Copilot CLI の user-level `settings.json` へ、共通テンプレートと OS 別の設定同期スクリプトで policy をマージする。sandbox は shell command、ローカル MCP server、filesystem policy を対象とし、LSP は対象外とする。

backend は macOS の Seatbelt、Linux、WSL、Codespaces、Dev Container の bubblewrap、Windows の ProcessContainer である。管理する設定と制約は [`copilot.md`](copilot.md#github-copilot-cli-local-sandbox)、初回値と設定保持の手順は [`operations.md`](operations.md#github-copilot-local-sandbox-の既定値) を参照する。

## git pre-commit フック

gitleaks の pre-commit は、global gitconfig の設定ベースフック `dotfiles-gitleaks` が `~/.local/bin/gitleaks-pre-commit` を起動する。Git 2.54 以降は、リポジトリの作成時期や `$GIT_DIR/hooks` の内容にかかわらず、すべてのリポジトリでこのフックを実行する。判断と保証範囲は [ADR-046](adr/046-gitleaks-pre-commit-via-config-hook.md) を参照する。

Git 2.54 以降は、macOS では Homebrew 版、Linux と WSL では git-core PPA 版を `run_once_before_10-install-packages` が導入し、Windows では WinGet Configuration の `Git.Git` で導入する。macOS では `~/.zprofile` が Homebrew 版を Apple Git より優先させる（[各シェルの読み込み経路](#各シェルの読み込み経路)）。Codespaces と Dev Container ではイメージ内の Git を使い、置き換えない（[README](../README.md#dev-container-ローカル)）。

`run_after_40-check-git-hooks` は `chezmoi apply` のたびに、実際に解決された Git の `git hook list` で `dotfiles-gitleaks` が有効かを確認する。無効なら、Git の版が古いのか設定が届いていないのかを区別して警告する。apply は失敗させず、Git も変更しない。

更新と確認は [`operations.md`](operations.md#git-pre-commit-フック)、症状別の復旧は [`troubleshooting.md`](troubleshooting.md#設定ベースフックが全リポジトリで動いていない) を参照する。

## プラットフォーム検出

| 変数 | 説明 |
|------|------|
| `.chezmoi.os` | `linux`, `darwin`, `windows` |
| `.isLinux` / `.isMac` / `.isWindows` | 上から導出 |
| `.isWSL` | Linux かつ `kernel.osrelease` に `microsoft` を含む。Docker Desktop の WSL2 バックエンドで動くコンテナはホストの WSL カーネルを共有するため、この変数だけでは実 WSL と区別できない。区別が要る箇所では `/proc/sys/fs/binfmt_misc/WSLInterop` の存在を併せて確認する（ADR-012） |
| `.codespaces` / `.devcontainer` | Codespaces は `CODESPACES` で判定する。Dev Container は、VS Code の Dev Containers 拡張が Dotfiles セットアップへ渡す `REMOTE_CONTAINERS` で判定する。判定結果は chezmoi の初期化時に設定へ保存されるため、後続の統合ターミナルに同じ環境変数がなくても維持される |
| `.windowsUser` / `.corpUser` | 非対話の `chezmoi init` では既存値を保持する。`.corpUser` は TTY がある場合、`.windowsUser` は TTY と WSL interop がある場合に入力を求める。Windows の `.windowsUser` は `USERNAME` から取得する |

## プラットフォーム機能契約

プラットフォーム機能契約は、利用者向けの公開関数、alias、補完、ツール導入について、Windows/PowerShell、macOS/zsh、Linux/zsh、WSL/zsh の利用目的を等価に保つための分類である（ADR-019）。開発者は公開機能を変更するときに4環境の実装を更新するか、実装しない理由と適用範囲を契約と文書へ記録する。

`tests/test_platform_parity.py` は、公開機能の分類と実装の対応を静的に検査する。各 OS での実行結果や上流配布物の可用性は保証しないため、開発者は環境固有の動作を実機で確認し、`review-repo` は契約、実装、CI の一致を点検する。

理由付き例外は次のとおりである。

- Windows の `e` は、Microsoft Edit を winget/DSC で管理する Windows 固有機能である（ADR-011）。PowerShell の `EDITOR` は `edit` とし、winget が PATH に配置した実体を使う
- Terraform は公式の PowerShell completion を提供していないため、補完はzshだけで提供する
- RadicleはWindows向け公式配布を確認できないため、`rad` の補完はzshだけで提供する
- bubblewrap は Linux と WSL の sandbox backend に必要である。macOS は Seatbelt、Windows は ProcessContainer を使うため導入しない

helm、gh、azd、trivy、kubectl、Azure CLIの補完はzshとPowerShellの両方で提供する。`fieldalignment` と `fast` は、Unix系とWindowsの両 install scriptで導入する。`gh-stack` の GitHub CLI 拡張は、未導入の場合だけ、OS 別のセットアップスクリプトで全環境へ導入する。

`ghcd` の fzf preview は、zshでは `ls -la`、Windowsでは `cmd.exe` の `dir /a` を使う。コマンドは異なるが、選択候補のリポジトリにある隠し項目を含む一覧を表示する目的は等価である。

## Git `includeIf`

`home/dot_gitconfig.tmpl` はベース設定のみを置き、`includeIf` でプラットフォーム差分を切り替える: `gitdir:/home/` → Linux/WSL、`gitdir:/Users/` → macOS、`gitdir/i:C:/` 等 → Windows。WSL は Linux 側を読みつつ、`.isWSL` と WSL interop の有無で 1Password 連携パスを切り替える。

## コミット署名

1Password SSH エージェントで SSH 署名する。`gpg.ssh.program` は環境別: macOS `/Applications/1Password.app/.../op-ssh-sign`、Linux `/opt/1Password/op-ssh-sign`、WSL `~/.local/bin/op-ssh-sign-wrapper.sh`（ADR-012: `op-ssh-sign-wsl.exe` の CRLF 出力を補正。bash の `set -o pipefail` と process substitution を使うため、`/usr/bin/env bash` で bash を解決できる必要がある）、Windows `C:/Users/<windowsUser>/.../op-ssh-sign.exe`。Dev Container / Codespaces では `commit.gpgsign = false`。

## PATH 管理（非対話シェル対応）

非対話シェル（GitHub Copilot のエージェント、IDE、スクリプト）では `.zshrc` / `$PROFILE` が読まれず、mise / brew 管理ツールが PATH から欠落する。対策として **POSIX 互換の `~/.profile` に共通 env を集約**し、各シェル起動ファイルから source する。

| OS | 仕込み先 | 内容 |
|----|---------|------|
| Unix 共通 | `~/.profile` | brew shellenv、`GOPATH`、`~/.local/bin` / `~/go/bin` / `~/.cargo/bin`、mise shims。`__DOTFILES_PROFILE_LOADED` で再実行抑止 |
| Unix 共通 | `~/.zprofile` / `~/.zshenv` / `~/.bash_profile` / `~/.bashrc` | いずれも `~/.profile` を source（login / 非login / 対話 bash を網羅） |
| macOS のみ | `~/.local/bin/<tool>` への mise shim symlink | `run_onchange_after_21-link-mise-shims.sh` が自動生成 |
| Windows | ユーザー環境変数 `Path` | `run_onchange_after_15` が `mise bin-paths` の実体ディレクトリを同期 |

### 各シェルの読み込み経路

`sh` / `bash(login)` は `.profile` を直接、`zsh(login)` は `.zprofile`、`zsh(非login)` は `.zshenv`、`bash(interactive non-login)` は `.bashrc` のみ読む。いずれからも `~/.profile` に誘導することで PATH が揃う。`bash -c` 等の非対話は親から env 継承する。

ただし macOS の login zsh では、並び順までは揃わない。`~/.zshenv` が `~/.profile` を読んだ後に `/etc/zprofile` が `path_helper` を実行し、`/etc/paths` に載るシステムディレクトリを先頭へ、それ以外を末尾へ移す。`~/.profile` は `__DOTFILES_PROFILE_LOADED` により再実行されないため、`~/.local/bin` や mise shims は `/usr/bin` より後ろに置かれたままになる。

`~/.zprofile` はこのうち `/opt/homebrew/opt/git/bin` だけを先頭へ戻す。gitleaks の設定ベースフックが git 2.54 以降を必要とするためである（ADR-046）。他のディレクトリを戻さないのは、システムツール全般を shadow したときの影響範囲を限定するためである。

### macOS GUI アプリ経由の PATH 注入

Dock / Spotlight / GitHub Desktop から起動された子プロセスは launchd 既定 PATH しか継承しない。特に **GitHub Desktop の GitHub Copilot SDK は `bash --norc --noprofile` で bash を spawn し、親が独自の hardcoded PATH を組む**ため、`.bashrc` / `BASH_ENV` / `launchctl setenv` では PATH 注入不可。唯一 **`~/.local/bin` だけは確実に含まれる**ため、`run_onchange_after_21-link-mise-shims.sh` が mise shims をそこへ symlink する。

- 言語ランタイム本体と実行可能な補助ファイルは除外する。対象はスクリプト内の `EXCLUDE_EXACT` / `EXCLUDE_PATTERN` を正本とする。Rust は mise の管理外であり、`cargo` / `rust` の shim は除外対象に含めない（ADR-016）
- 作成 symlink は state file (`${XDG_STATE_HOME}/chezmoi-dotfiles/mise-shim-links`) に記録され、管理対象だった symlink のみ自動掃除。手動で作ったものには触れない
- darwin 限定。Linux は `~/.profile` 経由、Windows は `run_onchange_after_15` が実体ディレクトリを User PATH へ同期する

### mise shims の制約

mise は POSIX では shims と `mise activate` を併用する。Windows の対話 PowerShell は `mise activate pwsh` を使うが、非対話プロセスは User PATH に同期した実体ディレクトリからコマンドを起動する。`run_onchange_after_15` は前回同期したディレクトリを state file で追跡し、更新時に旧 entry と `%LOCALAPPDATA%\mise\shims` だけを除去する。利用者が追加した他の PATH entry は保持する。

Windows の mise 設定は `activate_shims = false` とし、対話 PowerShell の activation が後続プロセスへ shim を追加しないようにする。mise は導入済みツールの実体ディレクトリを PATH に追加するため、通常の uv と Node/npm コマンドは実体から起動できる。未導入または lazy install のツールを shim 経由で初回起動する動作は使わない。

Windows の非対話プロセスで選ばれる版は、同期時のグローバル mise 設定に固定される。プロジェクト固有の `mise.toml` を反映する操作は、対話 PowerShell の activation または明示的な `mise exec -- <command>` を使う。同期後の User PATH が30,000文字を超える場合は、環境変数の切り詰めを避けるため apply を失敗させる。

### TypeScript language server の依存配置

mise の npm backend はパッケージごとにインストール先を分ける。`npm:typescript` の TypeScript 7.x は `tsc` の実行に使い、`npm:typescript-language-server` からは参照しない。language server が利用する `lib/tsserver.js` は、`run_after_22-install-typescript-lsp` が固定版の TypeScript 6.x を `~/.local/share/chezmoi-dotfiles/typescript-lsp` へ導入して提供する。スクリプトは mise 管理 Node と同じディレクトリの npm を使い、package version と `tsserver.js` が正しければ何もしない。不足または版違いの場合だけ再導入するため、初回適用で Node 導入を保留する Dev Container でも、`mise install` 後の次回適用で回復する。

GitHub Copilot CLI の `~/.copilot/lsp-config.json` は `initializationOptions.tsserver.path` で、この安定 prefix 配下の `node_modules/typescript/lib/tsserver.js` を指定する。mise の language server インストール先とバージョンをパスに含めないため、language server の更新後も設定は変わらない。LSP 用 TypeScript の版は `home/.chezmoidata.toml` を正本とする。

### mise lockfile の npm sidecar

mise は npm ツールの推移依存関係を `~/.config/mise/locks/` の `aube-lock.yaml` と `package.json` に保存し、`mise.lock` の `aube.path` と `aube.digest` から参照する。chezmoi source では再帰的な exact directory として管理し、`private_mise.lock` が参照しないパッケージや旧版のディレクトリを適用時に削除する。source 名は通常 `exact_locks` であり、権限属性が付く環境では `exact_private_locks` になる。

現行の `mise-upgrade` が受け付けて配布する lockfile の形式番号は 3 から 5 である。これらの形式では sidecar を `aube = { path = ..., digest = ... }` で参照する。参照方法が変わると、未参照 sidecar の整理で必要な sidecar まで削除するおそれがあるため、別の形式番号が生成された場合、両シェルの更新処理は sidecar の整理、source 更新、commit の前に停止する。

`mise-upgrade` は lockfile と sidecar を一括して退避・再生成・検証し、両方の chezmoi source 更新が完了してから commit する。lockfile と sidecar は `.gitattributes` で Git の改行変換を無効にし、生成時の byte 列を保持する。詳細な判断は [ADR-029](adr/029-mise-lockfile-v2-sidecars.md)、操作手順は [`operations.md`](operations.md#mise-upgrade) を参照する。

## MSVC リンカー解決 (Windows)

Windows で cargo が `windows-msvc` ターゲットをビルドするには MSVC の `link.exe` が必要（[ADR-017](adr/017-msvc-linker-env-var-override-windows.md)）。winget で導入する Coreutils for Windows の `link.exe`（ハードリンク作成コマンド）と名前が衝突し、Machine PATH 側が優先されるため PATH の並び替えでは解決できない。

- `reference/windows/configuration.dsc.yaml` で Visual Studio 2022 Build Tools + C++ ワークロード (`Microsoft.VisualStudio.Workload.VCTools`) を導入する。Build Tools 本体は通常権限の `WinGetPackage` で管理する。C++ ワークロードは `PSDscResources/Script` で管理し、`vswhere.exe` で MSVC の `link.exe` を検査して、不足するときだけ Visual Studio Installer を UAC 昇格して実行する
- `run_onchange_after_20-resolve-msvc-linker.ps1` が `vswhere.exe` で現在の `link.exe` を解決し、ユーザー環境変数 `CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER` に設定する。PATH に依存しないため $PROFILE を読まないシェル（GitHub Copilot のエージェント等）でも有効
- `{{ now }}` を script hash に埋め込み `chezmoi apply` の度に再評価するため、VS Build Tools の更新でツールセットのバージョンフォルダが変わっても追従する。解決結果が現在値と同じ場合は書き込まない
- `vswhere.exe` または MSVC の `link.exe` が見つからない場合は、メッセージを表示して正常終了し、`chezmoi apply` を止めない

## セットアップスクリプトの実行順

chezmoi は `run_*_before_*`、通常ファイル、`run_*_after_*` の順に適用し、同じフェーズではファイル名の番号順に実行する。全件一覧は変化しやすいため、gh-stack の導入と Git hook の確認を含む全実装は `home/run_*` を正本とする。

macOS と Linux では、`run_once_before_10-install-packages` が mise の導入より前に rustup を導入する（ADR-016）。mise 関連では、本体を導入する `run_once_before_20-install-mise`、lockfile 変更を同期する `run_onchange_after_15-mise-sync-tools`、通常適用時にツールを導入する `run_once_after_20-mise-install`、macOS の shim symlink を更新する `run_onchange_after_21-link-mise-shims`、LSP 用 TypeScript を確認する `run_after_22-install-typescript-lsp` の依存関係を保つ。通常ファイルの適用時に lockfile と `locks/` sidecar が揃ってから同期フックが動く。変更時は、mise 本体と設定の配置前に `mise install` を実行しないこと、LSP 用 TypeScript の導入前に Node が利用可能であること、Codespaces と Dev Container の分岐を壊さないことを確認する。

`.ps1` スクリプトの実行系は `.chezmoi.toml.tmpl` の `[interpreters.ps1]` で `pwsh -NoLogo -NoProfile -File` に固定している（ADR-023）。プロファイルを読まないため、スクリプトは Machine+User の PATH に載るものだけに依存できる。プロファイル経由でしか PATH に入らないツールは使えない。
