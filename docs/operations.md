# 日常の操作

dotfiles を使う端末での更新と変更の手順をまとめる。chezmoi と mise 自体の使い方は [chezmoi](https://www.chezmoi.io/user-guide/command-overview/) と [mise](https://mise.jdx.dev/getting-started.html) のドキュメントを参照する。

## 更新コマンドの一覧

`mise-upgrade`、`mise-self-update`、`uv-tools-upgrade` は、このリポジトリが zsh と PowerShell の両方に定義するコマンドである。

| 更新する対象 | コマンド | 補足 |
|---|---|---|
| dotfiles | `chezmoi update` | リポジトリを取得して適用する |
| mise で管理するツール | `mise-upgrade` | 全ツールを更新し、lockfile をコミットして push する |
| mise 本体 | `mise-self-update` | |
| `ty`、`specify-cli` | `uv-tools-upgrade` | |
| Rust toolchain | `rustup update stable` | rustup 自体は `rustup self update` |
| GitHub Copilot CLI | 自動更新、または `copilot update` | |
| Copilot のプラグイン | 自動更新 | |
| Azure Developer CLI | `azd update` | |
| `gh-stack` | `gh extension upgrade gh-stack` | [gh-stack の更新](#gh-stack-の更新) |
| Windows の WinGet パッケージ | `winget upgrade --all` | 一部は対象外になる（[WinGet の pin](#windows-の-winget-パッケージ)） |

`chezmoi apply` は、mise のツールを lockfile の版にそろえ、LSP 用 TypeScript を指定の版にそろえる。それ以外の導入済みのツール（mise 本体、Copilot CLI、rustup、azd、`gh-stack` など）は更新しない。導入スクリプトの固定版を変更しても、既存の端末には反映されない。

## 設定ファイルを編集する

ホーム側のファイルは直接編集せず、chezmoi のソースを編集して適用する。

```bash
chezmoi edit ~/.zshrc
chezmoi diff
chezmoi apply
```

ホーム側で変更したファイルをソースへ戻す場合は `chezmoi re-add <file>` を使う。

## mise のツール

### mise-upgrade

`mise-upgrade` は、mise で管理する全ツールを更新し、lockfile と npm sidecar を作り直して chezmoi のソースへ反映し、コミットして push する。コミットにはソースリポジトリ内のすべての変更（`git add -A`）が含まれ、現在のブランチへ push される。このため、実行前に認証済みの `gh` があり、ソースリポジトリに未コミットや未追跡の変更がないことを確認する。

```bash
git -C "$(chezmoi source-path)" status --short
mise-upgrade
```

ツールの更新、lockfile の生成、ソースへの反映の途中で失敗した場合や想定外の `mise WARN` が出た場合は、lockfile と sidecar を実行前の状態に戻して止まる。コミットや push の段階で失敗した場合は元に戻らないため、表示に従って手動で対処する。標準エラー出力に原因の警告と実行ログの保存先が表示されるので、そのログを確認する。リリース直後で保留された版や、未対応プラットフォームのスキップなど、既知の警告では止まらない。

### ツールを追加、変更する

1 つのツールだけを追加または変更し、他のツールの版を変えない場合は、次の手順を使う。`<tool>` は `node`、`npm:typescript` などに置き換える。

```bash
export GITHUB_TOKEN=$(gh auth token)
chezmoi edit ~/.config/mise/config.toml
chezmoi apply ~/.config/mise/config.toml
mise install <tool>
mise lock --global --platform linux-x64,linux-arm64,macos-arm64,windows-x64,windows-arm64 <tool>
mise install <tool>
mise reshim
chezmoi re-add ~/.config/mise/mise.lock
chezmoi forget --force ~/.config/mise/locks
chezmoi add --exact ~/.config/mise/locks
unset GITHUB_TOKEN
```

PowerShell では、トークンを `$env:GITHUB_TOKEN = gh auth token` で設定し、`--platform` の値を引用符で囲み、最後に `Remove-Item Env:GITHUB_TOKEN` でトークンを消す。`~/.config/mise/locks` がまだ chezmoi の管理下にない場合は、`chezmoi forget` が失敗するので省略する。Windows では最後に `chezmoi apply` を実行し、User PATH を同期する。

### 手動操作の重要ルール

lockfile を手で操作するときは、次を守る。守らないと、lockfile から他の環境のエントリが消えたり、sidecar と食い違ったりする。

- `mise lock` には `--global` と `--platform` を必ず指定する
- lockfile を削除して全ツールを再生成するときは `--bump` も指定する
- lockfile だけを `chezmoi re-add` しない。`~/.config/mise/locks` も同時に `chezmoi forget --force` と `chezmoi add --exact` で反映する
- lockfile を再生成する前に `~/.config/mise/locks` を削除しない。再生成した lockfile が参照しなくなった sidecar は、再生成の後に削除する
- sidecar が 1 つもなくなった場合は、`~/.config/mise/locks/.keep` を作ってディレクトリを chezmoi の管理下に残す。残さないと、他の端末で古い sidecar が削除されない

これらは `mise-upgrade` がすべて行うため、全ツールの再生成には `mise-upgrade` を使う。

### 対象プラットフォームの定義元

lockfile の対象プラットフォームは、[`home/dot_config/mise/config.toml.tmpl`](../home/dot_config/mise/config.toml.tmpl) の `[settings] lockfile_platforms` で定義する。`mise lock` の `--platform` には、この値と同じ一覧を指定する。

一覧にない環境で `mise install` を実行すると、その環境のエントリが lockfile に追加される（[mise のドキュメント](https://mise.jdx.dev/configuration/settings.html#lockfile_platforms)）。不要なエントリを消すには `mise-upgrade` で lockfile を作り直す。

### GitHub API のレート制限

mise は GitHub API を使うため、未認証ではレート制限に達しやすい。`mise install` が失敗した場合は、GitHub CLI のトークンを渡して再実行する。

```bash
gh auth login
GITHUB_TOKEN=$(gh auth token) mise install
```

トークンは `.zshrc` や `$PROFILE` に書かない。

### mise 本体の更新

mise 本体は、macOS と Linux では固定版の公式リリース、Windows では公式 installer で `~/.local/bin` に導入する。既に導入済みの mise は置き換えない。更新は全環境で `mise-self-update` を使い、プラグインと管理ツールは更新しない。

macOS で Homebrew の mise を使っている場合は、`command -v mise` で実体を確認してから Homebrew で更新する。

## uv tool のツール

`ty` と `specify-cli` は `uv tool` で管理する。`uv-tools-upgrade` はこの 2 つだけを更新し、他の `uv tool` には触れない。Spec Kit の integration や extension を更新する場合は、対象プロジェクトで `specify integration upgrade <key>` と `specify extension update` を実行する。

## Rust toolchain の更新

Rust toolchain は全環境で rustup が管理し、`mise-upgrade` の対象外である。

```bash
rustup update stable
rustc --version
```

プロジェクトの `rust-toolchain.toml` が版を指定している場合は、そちらが優先される。

## sandbox で使う Python を準備する

Copilot の sandbox 内では uv managed Python を読み取れるが、新しい版を導入できない。必要な版は sandbox の外で導入し、`chezmoi apply` で保存先を許可してから Copilot CLI を再起動する。

```bash
uv python install 3.14
chezmoi apply
```

`UV_PYTHON_INSTALL_DIR` を変更した場合も、その環境で `chezmoi apply` を再実行する。

## Windows の WinGet パッケージ

Windows のパッケージは `reference/windows/configuration.dsc.yaml` で導入する。独自の updater で更新するパッケージには blocking pin を設定し、`winget upgrade --all` で置き換えられないようにする。

| WinGet ID | 日常の更新 | blocking pin |
| --- | --- | --- |
| `GitHub.CopilotApp` | アプリ内の updater | あり |
| `GitHub.Copilot` | `copilot update` | あり |
| `Rustlang.Rustup` | `rustup self update` | あり |
| `Microsoft.Azd` | `azd update` | なし |

pin の状態は `winget pin list --source winget` で確認する。pin が外れている場合は、DSC を再適用する。

```powershell
winget configure -f "$(chezmoi source-path)\..\reference\windows\configuration.dsc.yaml"
```

WinGet の登録と実体を合わせ直す場合は、pin を残したまま `--force` を付ける。更新候補がない場合は `upgrade` の代わりに `install` を使う。

```powershell
winget upgrade --id <ID> --exact --source winget --disable-interactivity --force
```

## gh-stack の更新

`gh-stack` は未導入の場合だけ導入され、`chezmoi apply` では更新されない。更新候補を確認し、リリースノートを読んでから更新する。

```bash
gh extension upgrade gh-stack --dry-run
gh extension upgrade gh-stack
gh stack --version
```

## git pre-commit フック

gitleaks フックの状態は、対象のリポジトリで次のコマンドを実行して確認する。`global` スコープに `dotfiles-gitleaks` が表示され、`disabled` と表示されていなければ有効である。フックは gitleaks 本体が見つからない場合、警告を表示して検査せずに commit を通す。

```bash
git hook list --show-scope pre-commit
```

現在のリポジトリだけで無効にする場合は次を実行する。元に戻すには `git config --local --unset hook.dotfiles-gitleaks.enabled` を実行する。

```bash
git config --local hook.dotfiles-gitleaks.enabled false
```

## `run_once_*` の再実行

導入スクリプトをもう一度実行する場合は、実行記録を消してから適用する。`run_once_` の記録は `scriptState`、`run_onchange_`（Windows の User PATH 同期など）の記録は `entryState` にある（[chezmoi のドキュメント](https://www.chezmoi.io/user-guide/use-scripts-to-perform-actions/#clear-the-state-of-all-run_onchange_-and-run_once_-scripts)）。

```bash
chezmoi state delete-bucket --bucket=scriptState
chezmoi state delete-bucket --bucket=entryState
chezmoi apply
```
