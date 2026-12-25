# トラブルシューティング

症状ごとに原因と対処をまとめる。各節の見出しは、表示されるメッセージか症状である。

- [セットアップと chezmoi](#セットアップと-chezmoi)
- [mise](#mise)
- [PATH とコマンド](#path-とコマンド)
- [Git](#git)
- [GitHub Copilot sandbox](#github-copilot-sandbox)
- [Windows](#windows)
- [Dev Container](#dev-container)

## セットアップと chezmoi

### `warning: config file template has changed`

`.chezmoi.toml.tmpl` が更新され、chezmoi の設定ファイルが古くなっている。リポジトリ名を付けて `chezmoi init` を実行する。リポジトリ名を省略すると、ソースディレクトリが空になる。

```bash
chezmoi init torumakabe
```

`windowsUser` と `corpUser` を変更する場合は、対話シェルで実行する。

### `run_once_*` スクリプトが警告やエラーを出す

任意のツールの導入失敗は警告として表示され、適用は続く。表示されたコマンドを手動で再実行する。Oh My Zsh の取得や Docker の導入など、後続の処理に必要なものが失敗すると適用は止まる。原因を取り除いてから [`run_once_*` を再実行](operations.md#run_once_-の再実行)する。

Codespaces 以外の Linux と macOS では、パッケージの導入で sudo のパスワードを求める。

### GitHub API や `gh extension install` が SAML 403 で失敗する

```text
Resource protected by organization SAML enforcement.
```

GitHub CLI のトークンに、対象 organization の SAML SSO 承認がない。ブラウザーで `https://github.com/orgs/<organization>/sso` を開いて SSO を完了し、GitHub CLI を再認証してから再適用する。Windows と WSL は認証情報を別々に持つため、それぞれで実行する。

```bash
gh auth refresh --hostname github.com
chezmoi apply
```

## mise

### `mise install` が失敗する

多くは GitHub API のレート制限である。[トークンを渡して再実行](operations.md#github-api-のレート制限)する。

### `dependency sidecar ... path not found`

lockfile が参照する `~/.config/mise/locks/` の sidecar が配置されていない。lockfile と sidecar を先に適用してから、全体を適用する。

```bash
chezmoi apply ~/.config/mise/mise.lock ~/.config/mise/locks
chezmoi apply
```

lockfile や sidecar が壊れている場合は、`mise-upgrade` で作り直す。

### `mise.lock has changed since chezmoi last wrote it?` と聞かれる

配置済みの `~/.config/mise/mise.lock` が、ソースと異なる。多くは、`lockfile_platforms` にない環境で `mise install` を実行し、エントリが増えたことが原因である。TTY のない環境では `could not open a new TTY` で止まる。

差分を確認し、残す必要のない変更であれば、lockfile をソースの内容に戻す。

```bash
chezmoi diff ~/.config/mise/mise.lock
chezmoi apply --force ~/.config/mise/mise.lock
```

### `mise install` が `aube install failed: failed to resolve dependencies` で止まる

mise は npm ツールを [aube](https://aube.jdx.dev/) で導入する。aube は、導入する版より古い版のほうが強い公開証跡を持つ場合に導入を止める。

エラーの版に `~aube~` が含まれる場合は、lockfile の再生成で `--bump` を付けなかったことが原因である。`mise-upgrade` で作り直す。

それ以外の場合は、失敗したパッケージについて、導入できない版と古い版の公開者と証跡を比べる。

```bash
npm=$(dirname "$(mise which node)")/npm
"$npm" view "<package>@<version>" _npmUser dist.attestations dist.integrity --json
```

証跡の後退は、正当な公開方法の違いでも、配布物の差し替えでも起こる。例外を追加する前に、次の両方を確認する。確認できない場合は例外を追加しない。

- 利用中のレジストリ（プロキシ）と npmjs.org で、同じ版のメタデータが一致する。npmjs.org にある証跡をプロキシが返さない場合は、プロキシの管理者に報告する
- 配布された tarball の内容が、その版のソースタグと一致する

確認できた場合だけ、そのツールの `trust_policy_excludes` に対象のパッケージと版を指定する。パッケージ名だけを指定すると、そのパッケージの将来の版も検査しなくなる。`npm.shell_out=true` は全パッケージの検査を外すため使わない。

```toml
"npm:some-tool" = { version = "latest", trust_policy_excludes = ["some-package@1.2.3"] }
```

`npm:@microsoft/vally-cli` は現在 `qs` を除外している。外す条件は [リポジトリの指示](../.github/copilot-instructions.md#ワークアラウンド定期チェック対象) にある。

### シェル起動時に `mise WARN missing:` が出る

lockfile が更新された後、ツールの導入が済んでいない。通常は `chezmoi apply` が自動で同期する。手動でツールを削除した場合などは、次を実行する。

```bash
mise install
mise reshim
```

## PATH とコマンド

### 非対話シェルでコマンドが見つからない

Copilot のエージェント、IDE のタスク、スクリプトから `uv` や `node` などが `command not found` になる場合は、PATH の設定が配置されていないか、起動元が古い PATH を持っている。

1. `chezmoi apply` を実行する
2. Copilot CLI や IDE など、コマンドを起動するアプリを再起動する
3. 直らない場合は [`run_once_*` を再実行](operations.md#run_once_-の再実行)する

macOS と Linux では次で確認する。`~/.local/bin` と `~/.local/share/mise/shims` が含まれていればよい。

```bash
echo "$PATH" | tr ':' '\n'
command -v uv
```

Windows では、mise のツールの実体ディレクトリが User PATH に含まれることを確認する。

```powershell
mise which uv
[Environment]::GetEnvironmentVariable('Path', 'User') -split ';'
```

PATH の仕組みは [`architecture.md`](architecture.md#path-の設定) を参照する。

### Windows で `uv is not a valid shim` が出る

mise の shim が PATH に残っている。`Get-Command uv -All` で起動元を確認する。

- 対話 PowerShell の PATH に shim がある場合は、mise 設定に `activate_shims = false` があることを確認し、新しい PowerShell を起動する
- User PATH に `%LOCALAPPDATA%\mise\shims` がある場合は、[`run_once_*` を再実行](operations.md#run_once_-の再実行)して User PATH の同期を動かす

その後、Copilot CLI を再起動する。

### Codespaces や Dev Container で `copilot` の版が古い

イメージに含まれる `/usr/local/bin/copilot` が使われている。`type -a copilot` の先頭が `~/.local/bin/copilot` になっているか確認する。`~/.local/bin/copilot` がない場合は、[`run_once_*` を再実行](operations.md#run_once_-の再実行)して導入する。

```bash
exec zsh -l
type -a copilot
```

`command -v copilot` は VS Code 拡張の shim を返すことがあるため、確認には `type -a` を使う。

### TypeScript language server が TypeScript を見つけられない

Copilot CLI のログに `Could not find a valid TypeScript installation` が出る場合は、LSP 用の TypeScript が導入されていない。mise の Node を導入した後に `chezmoi apply` を実行し、`tsserver.js` があることを確認する。

```bash
chezmoi apply
test -f ~/.local/share/chezmoi-dotfiles/typescript-lsp/node_modules/typescript/lib/tsserver.js
```

Windows では `Test-Path "$HOME\.local\share\chezmoi-dotfiles\typescript-lsp\node_modules\typescript\lib\tsserver.js"` で確認する。その後 Copilot CLI を再起動する。

## Git

### 設定ベースフックが全リポジトリで動いていない

`git hook list --show-scope pre-commit` に `dotfiles-gitleaks` が表示されない場合は、Git の版か設定を確認する。

```bash
git --version
git config --global --get-regexp '^hook\.dotfiles-gitleaks\.'
```

Git が 2.54 以上で設定が表示されない場合は、`chezmoi apply ~/.gitconfig` を実行する。Git が古い場合は更新する。

| 環境 | コマンド |
|---|---|
| macOS | `brew install git` |
| Linux、WSL | `sudo add-apt-repository -y ppa:git-core/ppa && sudo apt-get update && sudo apt-get install -y git` |
| Windows | `winget upgrade --id Git.Git` |
| Codespaces、Dev Container | イメージか Git の Feature を更新する |

更新しても `git --version` が変わらない場合は、`command -v git` で、PATH の前に別の Git がないか確認する。macOS では新しい login シェルで確認する。

### commit が `gitleaks-pre-commit not found` で拒否される

フックが起動するスクリプトが配置されていない。

```bash
chezmoi apply ~/.local/bin/gitleaks-pre-commit
```

## GitHub Copilot sandbox

### `sandbox.enabled` が想定と異なる

`/sandbox` が managed または locked と表示される場合は、管理設定が sandbox を有効にしている。Codespaces と Dev Container 以外では、このリポジトリがそう設定している（[管理設定による既定の有効化](copilot.md#管理設定による既定の有効化)）。セッション内でも無効にできない場合は、組織の別の管理設定が優先されている。

利用者設定は次で確認する。`true` か `false` なら、その値が次回の `chezmoi apply` でも保持される。

```bash
jq .sandbox.enabled ~/.copilot/settings.json
```

`chezmoi apply` が `sandbox.enabled` の型エラーで止まる場合は、値を `true` か `false` に直すか、キーを削除して再実行する。

### Linux で sandbox 内のコマンドが失敗する

bubblewrap と user namespace が使えるか確認する。`bwrap` は 0.5.0 以上が必要である。最後のコマンドが失敗する場合は、OS、WSL、コンテナランタイムの user namespace の設定を見直す。

```bash
bwrap --version
bwrap --unshare-user --uid 0 --gid 0 --ro-bind / / true
```

### sandbox 内で uv や Python が使えない

`uv was not found` の警告が出た場合は、uv を導入してから `chezmoi apply` を再実行する。`uv python dir failed` で止まった場合は、通常のシェルで `uv python dir` が絶対パスを返すか確認する。

必要な Python がない場合は、[sandbox の外で導入](operations.md#sandbox-で使う-python-を準備する)する。キャッシュに書き込めない場合は、`UV_CACHE_DIR` を設定していないか確認し、Copilot CLI を更新する。

### macOS で `git` や `curl` が `cert already in hash table` で失敗する

login Keychain に `GitHub Copilot credential proxy` の CA 証明書が登録されていると、sandbox の CA バンドルで証明書が重複する（[github/copilot-cli#5794](https://github.com/github/copilot-cli/issues/5794)）。

1. 通常のシェルで `copilot sandbox ca remove` を実行する
2. Copilot app のセッションでは `/restart-session` を実行する
3. 以後、Copilot CLI が CA の信頼を案内しても承認しない

## Windows

### `cargo build` が `link.exe` のエラーで失敗する

Coreutils の `link.exe` が呼ばれているか、MSVC の Build Tools が導入されていない。

1. Build Tools が未導入なら、対話型 PowerShell で DSC を適用し、UAC を承認する。再起動を求められたら再起動する
2. `chezmoi apply` を実行する
3. 新しいシェルで、リンカーの設定を確認する

```powershell
winget configure -f "$(chezmoi source-path)\..\reference\windows\configuration.dsc.yaml"
[Environment]::GetEnvironmentVariable('CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER', 'User')
```

### `winget upgrade --all` で一部のパッケージが更新されない

Copilot app、Copilot CLI、rustup には blocking pin を設定しており、各 updater で更新する（[WinGet の pin](operations.md#windows-の-winget-パッケージ)）。

## Dev Container

### mise のツールが入っていない

コンテナの作成時には `mise install` を実行しない。起動後に [README の手順](../README.md#dev-container-ローカル)を実行する。

### npm registry へ接続できない

ホストの npm 設定はコンテナへ引き継がない。`npm config get registry` で設定を確認し、組織がレジストリを指定している場合だけ、その URL を `npm config set registry` で設定する。ホストのトークンや `.npmrc` はコンテナへコピーしない。
