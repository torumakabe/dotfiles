# しくみ

dotfiles がどのファイルをどの環境へ配り、どの順でツールを導入するかを説明する。各方式を選んだ理由は [ADR 一覧](adr/INDEX.md) を参照する。

## 全体像

リポジトリの `home/` が [chezmoi](https://www.chezmoi.io/) のソースである。`chezmoi apply` は OS ごとにテンプレートを展開してホームディレクトリへ配置し、`run_*` スクリプトでツールの導入と設定の同期を行う。開発ツールの版は [mise](https://mise.jdx.dev/) の設定と lockfile で固定する。

```mermaid
flowchart LR
  repo["dotfiles リポジトリ"] --> src["home/<br>chezmoi ソース"]
  repo --> inst[".copilot/<br>ユーザーレベル指示"]
  src -->|chezmoi apply| files["~ 配下の設定ファイル"]
  src -->|run_* スクリプト| tools["OS パッケージ、mise、<br>Copilot CLI などの導入"]
  files --> mise["mise の設定と lockfile"]
  mise -->|mise install| devtools["開発ツール"]
  inst -->|include| files
  inst -->|クラウドの dotfiles 同期| cloud["Copilot クラウドセッション"]
```

## ディレクトリ構成

```text
home/                            chezmoi のソース
├── .chezmoi.toml.tmpl           環境判定の変数と chezmoi 設定
├── .chezmoiignore               環境ごとに配布しないファイル
├── .chezmoidata.toml            固定版などのテンプレート用データ
├── .chezmoitemplates/           複数ファイルが使う部品（Copilot 設定、Windows の PATH 同期など）
├── dot_profile.tmpl             Unix の共通環境変数と PATH
├── dot_{zprofile,zshenv,bash_profile,bashrc}.tmpl   ~/.profile を読み込むだけ
├── dot_zshrc.tmpl               対話 zsh の関数、alias、補完
├── PowerShell_profile.ps1.tmpl  PowerShell の関数、alias、補完
├── dot_gitconfig*.tmpl          Git 設定（OS 別と会社用）
├── dot_config/mise/             mise の設定、lockfile、npm 依存の sidecar
├── dot_local/bin/               gitleaks フックの起動スクリプトなど
├── private_dot_copilot/         ~/.copilot/ に置く指示、MCP、LSP の設定
└── run_*                        導入と同期のスクリプト
.copilot/copilot-instructions.md ユーザーレベル指示の本体
.devcontainer/                   このリポジトリを開発する Dev Container
reference/windows/               Windows の WinGet Configuration（DSC）
tests/                           単体テスト
```

## 環境ごとの違い

| 環境 | OS パッケージ | Copilot CLI | コミット署名 | Copilot sandbox の backend | sandbox の初期値 |
|---|---|---|---|---|---|
| macOS（Apple Silicon） | Homebrew | 公式リリースを `~/.local/bin` へ | 1Password SSH | Seatbelt | 有効 |
| Linux | apt | 公式リリースを `~/.local/bin` へ | 1Password SSH | bubblewrap | 有効 |
| WSL | apt | 公式リリースを `~/.local/bin` へ | Windows 側の 1Password を wrapper 経由で使用 | bubblewrap | 有効 |
| Windows | WinGet（DSC） | WinGet | 1Password SSH | ProcessContainer | 有効 |
| Codespaces、Dev Container | イメージと Feature、一部は apt | 公式リリースを `~/.local/bin` へ | 無効 | bubblewrap | 無効 |

全環境で、開発ツールは mise、Rust toolchain は rustup、`ty` と `specify-cli` は `uv tool`、`gh-stack` は `gh extension` で管理する。各ツールの更新方法は [`operations.md`](operations.md#更新コマンドの一覧) にまとめている。

## 環境の判定

テンプレートは次の変数で分岐する。値は `chezmoi init` のときに決まり、chezmoi の設定ファイルに保存される。

| 変数 | 意味 |
|---|---|
| `.chezmoi.os` | `linux`、`darwin`、`windows` |
| `.isLinux`、`.isMac`、`.isWindows` | `.chezmoi.os` から導出 |
| `.isWSL` | Linux でカーネル名に `microsoft` を含む。Docker Desktop のコンテナも該当するため、実際の WSL かどうかが必要な箇所では WSL interop の有無も確認する |
| `.codespaces`、`.devcontainer` | 環境変数 `CODESPACES`、`REMOTE_CONTAINERS` から判定 |
| `.windowsUser` | WSL で Windows 側の 1Password を指すパスに使う。WSL では対話実行時に入力を求める |
| `.corpUser` | 会社用 Git 設定を有効にする。対話実行時に入力を求める |

非対話の `chezmoi init` は、`.windowsUser` と `.corpUser` の既存値を保持する。

## セットアップスクリプトの実行順

chezmoi は `run_*_before_*`、通常ファイル、`run_*_after_*` の順に処理し、同じ段階ではファイル名の番号順に実行する。`run_once_` は初回だけ、`run_onchange_` は内容が変わったときだけ、`run_` は毎回実行する。主なスクリプトは次のとおり。「Linux」には Codespaces と Dev Container を含む。

| スクリプト | 対象 | 役割 |
|---|---|---|
| `run_once_before_10-install-packages` | macOS、Linux | OS パッケージ、Git、rustup、azd などを導入。コンテナでは一部を省略 |
| `run_once_before_15-install-copilot-cli` | macOS、Linux | Copilot CLI を `~/.local/bin` へ導入 |
| `run_once_before_20-install-mise` | 全環境 | mise 本体を `~/.local/bin` へ導入 |
| `run_once_after_10-setup-shell` | macOS、Linux | Oh My Zsh と zsh-completions を導入 |
| `run_onchange_after_15-mise-sync-tools` | 全環境 | lockfile の変更時に `mise install` を実行。Windows では User PATH も同期 |
| `run_onchange_after_20-resolve-msvc-linker` | Windows | Rust 用の MSVC リンカーを設定 |
| `run_once_after_20-mise-install` | macOS、Linux。ローカルの Dev Container を除く | mise のツールを初回導入 |
| `run_onchange_after_21-link-mise-shims` | macOS | mise shim を `~/.local/bin` へリンク |
| `run_after_22-install-typescript-lsp` | 全環境 | LSP 用 TypeScript を導入 |
| `run_once_after_30-install-tools` | Codespaces と Dev Container 以外 | `uv tool` などの追加ツールを導入 |
| `run_after_31-install-gh-stack` | 全環境 | `gh-stack` が未導入なら導入 |
| `run_after_35-configure-copilot-sandbox` | 全環境 | Copilot CLI の `settings.json` へ設定をマージ |
| `run_after_36-configure-copilot-managed-settings` | 全環境 | Copilot の管理設定ファイルを配置 |
| `run_after_40-check-git-hooks` | 全環境 | gitleaks フックが有効か確認して警告 |
| `run_after_45-check-copilot-sandbox` | Linux | bubblewrap が使えるか診断 |

`.ps1` スクリプトは `pwsh -NoProfile` で実行するため、PowerShell profile で追加した PATH には依存できない。

## PATH の設定

GitHub Copilot のエージェントや IDE が起動する非対話シェルは `.zshrc` や `$PROFILE` を読まない。このため、mise などのコマンドを見つけるための PATH は、対話設定とは別の場所で設定する。

### macOS と Linux

`~/.profile` が Homebrew、`~/.local/bin`、`~/go/bin`、`~/.cargo/bin`、mise shims を PATH に加える。`~/.zprofile`、`~/.zshenv`、`~/.bash_profile`、`~/.bashrc` はいずれも `~/.profile` を読み込むため、zsh と bash のどちらでも、login か対話のシェルなら同じディレクトリが PATH に入る。`bash -c` のような非対話シェルは、起動元の PATH をそのまま使う。

ただし macOS の login zsh では、`/etc/zprofile` がシステムのディレクトリを PATH の先頭へ移すため、並び順は変わる。`~/.zprofile` は Homebrew の Git だけを先頭へ戻し、gitleaks フックに必要な版の Git を使えるようにする。

### macOS の GUI アプリ

GitHub Desktop の GitHub Copilot は、`~/.profile` を読まないシェルを独自の PATH で起動する。この PATH には mise shims が含まれず、`~/.local/bin` は含まれる。`run_onchange_after_21-link-mise-shims` は mise shims を `~/.local/bin` へシンボリックリンクする。言語ランタイム本体などはリンクから除外し、対象はスクリプト内の `EXCLUDE_EXACT` と `EXCLUDE_PATTERN` で決める。スクリプトが作ったリンクは state file に記録し、不要になったものだけを削除する。

### Windows

`run_onchange_after_15-mise-sync-tools` は `mise bin-paths` が返す各ツールの実体ディレクトリをユーザー環境変数 `Path` に同期する。前回同期したディレクトリは `~\.local\state\chezmoi-dotfiles\mise-windows-user-paths.txt` に記録し、利用者が追加した他のエントリは変更しない。同期するときは、`%LOCALAPPDATA%\mise\shims` も User PATH から除く。同期は lockfile や同期処理が変わったときに実行される。対話 PowerShell は `mise activate pwsh` を使い、mise 設定の `activate_shims = false` により shim を PATH に追加しない。

非対話プロセスが使うツールの版は、同期した時点のグローバル設定で決まる。プロジェクトの `mise.toml` に従う版を使う場合は、対話 PowerShell か `mise exec -- <command>` を使う。

## Git の設定

`dot_gitconfig.tmpl` は共通設定を置き、`includeIf` でリポジトリのパスに応じて OS 別の設定を読み込む。`.corpUser` を設定した場合は会社用の設定も配布する。

### コミット署名

1Password の SSH エージェントで署名する。署名プログラムの場所は OS ごとに異なり、WSL では Windows 側の `op-ssh-sign-wsl.exe` を `~/.local/bin/op-ssh-sign-wrapper.sh` 経由で呼ぶ。Codespaces と Dev Container では署名を無効にする。

### git pre-commit フック

global gitconfig の設定ベースフック `dotfiles-gitleaks` が、commit 時に `~/.local/bin/gitleaks-pre-commit` を実行し、[gitleaks](https://github.com/gitleaks/gitleaks) で秘密情報を検査する。このフックはすべてのリポジトリで動作し、Git 2.54 以上を必要とする。

Git は macOS では Homebrew、Linux と WSL では git-core PPA、Windows では WinGet から導入する。Codespaces と Dev Container ではイメージ内の Git を使う。`run_after_40-check-git-hooks` は `chezmoi apply` のたびにフックが有効か確認し、無効なら原因を警告する。

## mise lockfile の npm sidecar

mise は npm ツールの依存関係を `~/.config/mise/locks/` に保存し、`mise.lock` から参照する。chezmoi はこのディレクトリを exact directory（`exact_locks`）として管理するため、lockfile が参照しなくなった sidecar は適用時に削除される。lockfile と sidecar は対で更新する必要があり、通常は [`mise-upgrade`](operations.md#mise-upgrade) を使う。

## TypeScript language server

Copilot CLI の TypeScript language server は、`run_after_22-install-typescript-lsp` が `~/.local/share/chezmoi-dotfiles/typescript-lsp` に導入した TypeScript 6.x の `tsserver.js` を使う。mise の `npm:typescript`（7.x）はコンパイラー用である。LSP 用の版は `home/.chezmoidata.toml` で指定する。

## MSVC リンカー解決 (Windows)

Windows では、Coreutils の `link.exe` が MSVC の `link.exe` より PATH の前にあるため、Rust のビルドが失敗する。`run_onchange_after_20-resolve-msvc-linker` は `vswhere.exe` で MSVC の `link.exe` を探し、ユーザー環境変数 `CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER` に設定する。`chezmoi apply` のたびに再評価し、Build Tools が見つからなければ何もせず終了する。Build Tools と C++ ワークロードは DSC で導入する。

## プラットフォーム機能契約

利用者向けの関数、alias、補完、ツール導入は、Windows/PowerShell、macOS/zsh、Linux/zsh、WSL/zsh で同じ目的を果たすようにそろえる。対応表は `tests/test_platform_parity.py` の `PLATFORM_CONTRACT` にあり、テストが実装と照合する。

一部の環境でだけ提供する機能と理由は次のとおり。

- **`e`（Microsoft Edit）**：Windows だけで WinGet から導入する。PowerShell の `EDITOR` は `edit`
- **Terraform の補完**：公式の PowerShell 補完がないため zsh だけ
- **`rad`（Radicle）の補完**：Windows 向けの公式配布がないため zsh だけ
- **bubblewrap**：Linux と WSL の sandbox backend。macOS と Windows は別の backend を使うため導入しない

`ghcd` のプレビューは、zsh では `ls -la`、Windows では `dir /a` を使い、どちらも隠しファイルを含む一覧を表示する。
