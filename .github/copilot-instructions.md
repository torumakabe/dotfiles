# GitHub Copilot Instructions（リポジトリレベル）

このリポジトリは **chezmoi** と **mise** でクロスプラットフォームの dotfiles を管理している。

このファイル、`.github/instructions/`、`.github/agents/` はリポジトリ自身用、`home/` 配下は開発環境への配布用である。配布する GitHub Copilot 設定の対象と適用範囲は `docs/copilot.md` を参照する。

## 知識ソース

- **設計判断**: `docs/adr/INDEX.md`（一覧）
- **文書**: `README.md` と `docs/`。各文書の役割は [`.github/instructions/docs.instructions.md`](instructions/docs.instructions.md#記述の置き場所)
- **エージェント**: `.github/agents/` の `manage-adr`（ADR ライフサイクル）、`review-repo`（リポジトリ整頓）

## 記述の置き場所

指示や文書を変更するときは、[`.github/instructions/docs.instructions.md`](instructions/docs.instructions.md) の割り当てと書く内容に従う。

## ADR

- ADR を作成、変更、レビューするとき、または ADR にするか判断するときは、[`.github/instructions/adr.instructions.md`](instructions/adr.instructions.md) に従う
- 実装の変更が Accepted な ADR の決定と矛盾する場合は、実装を決定に合わせるか、ADR の置換を提案する

## プラットフォーム機能契約

- 利用者向け機能は Windows/PowerShell、macOS/zsh、Linux/zsh、WSL/zsh で等価にする
- 公開関数、alias、補完、ツール導入を追加・変更するときは、全対象の実装と `tests/test_platform_parity.py` の共有テストを更新する。実装しない環境がある場合は、理由と適用範囲を同テストの契約と関連文書へ記録する

## テスト対象と実行環境

- このリポジトリは開発環境を構築・管理する。GitHub Copilot CLI や app など管理対象の環境内から管理処理を実行できることは要件にしない
- 単体テストは純粋ロジック、静的検査、小さく隔離した入出力を対象とする。OS、filesystem、process、package manager、導入済みコマンド、sandbox backend、コンテナ、ユーザープロファイルに依存する動作は、その対象環境で確認する
- 対象環境を用意できない場合は、テンプレート生成結果や構文などを静的に確認する。別環境での擬似実行を動作確認として扱わず、必要な実機検証を関連文書に記録する

## パッケージレジストリとネットワークの前提

- npm や PyPI などの公開レジストリへ直接アクセスできない端末がある。ツールの導入、更新、メタデータ確認は、端末固有の設定（`uv.toml`、`.npmrc`、環境変数など）が指すプライベートレジストリやプロキシ経由で動く前提とする
- 公開レジストリ（`registry.npmjs.org` や `pypi.org` など）の URL へ直接問い合わせたり、直接到達できることを前提にした実装、確認手順、テストを書かない

## chezmoi 操作のトラップ

- `private_mise.lock` の `private_` は属性で、ターゲット名から除かれる。ソース名と配置先の `mise.lock` を区別して記す
- `chezmoi execute-template --init` の `--stdinisatty` は既定 true で、実際の stdin を見ない。非対話経路を検査するテストでは明示的に渡す。詳細は `tests/test_chezmoi_config_template.py` の `ConfigTemplateBehaviourTests` docstring

## mise 操作のトラップ

- グローバル設定の lockfile を操作する `mise lock` では **`--global`** と **`--platform`** を必ず指定する。理由と対象プラットフォームは [`docs/operations.md`](../docs/operations.md#手動操作の重要ルール) を参照する
- `lockfile = true` で `mise install` が実際にインストールすると lockfile も更新される。`[settings] lockfile_platforms` で定義した対象プラットフォームには実行中の環境が常に加わり、既存エントリは削除されない。詳細は [`docs/operations.md`](../docs/operations.md#対象プラットフォームの定義元) を参照する
- mise の backend を変更した場合は、必要に応じて `mise install --force <tool>` で再導入し、`mise ls`、`mise which`、ツールの実行で確認する。再導入に失敗したら、backend 固有の install path と原因を調べる

## プラットフォーム制約（定期チェック対象）

mise 設定を変更する際は、以下のツールの対応状況を確認し、解消されていれば条件分岐やバックエンド変更を元に戻す:

- **cargo-make**: linux/arm64 未提供（[sagiegurari/cargo-make#541](https://github.com/sagiegurari/cargo-make/issues/541)）

## ワークアラウンド（定期チェック対象）

- **GitHub Copilot sandbox の Windows mise shim 回避**: Windows ProcessContainer 内では mise shim が config、lockfile、state を読めず `uv is not a valid shim` になるため、`mise bin-paths` が返す実体ディレクトリを User PATH の先頭へ同期し、state file `~\.local\state\chezmoi-dotfiles\mise-windows-user-paths.txt` で前回分を管理する（ADR-013）。ProcessContainer 内で shim が config、lockfile、state を解決し、非対話 PowerShell tool から `jq`、`rg`、`uv` を起動できるようになったら、PATH 同期、state file、関連テストを撤去し、PATH から同期済みエントリを削除する
- **GitHub CLI の `symlink_bins` 上書き（Windows）**: mise 2026.12.13 の [jdx/mise#17156](https://github.com/jdx/mise/pull/17156) で `github-cli` の既定が `symlink_bins = true` になった。Windows の mise は導入オプションを導入先の識別に含めるため、更新前に導入した同じ版の gh を未導入と判定し、`mise WARN missing: github-cli@<version>` を出す。`home/dot_config/mise/config.toml.tmpl` で Windows に限り `symlink_bins = false` を指定し、既存の導入を使う。lockfile の gh の版が上がると再導入が必要になるため、その更新と同じ変更で上書きを外し、Windows の通常の PowerShell と GitHub Copilot CLI の非対話 PowerShell tool から `gh --version` を実行できることを確認する
- **Visual Studio Build Tools の WinGet Configuration v2 昇格**: Build Tools 本体は通常権限の `WinGetPackage`、C++ ワークロードは `vswhere.exe` で MSVC の `link.exe` を検査して必要時だけ対話型セッションから Visual Studio Installer を UAC 昇格する `PSDscResources/Script` で管理する。通常権限から `securityContext: elevated` のユニットを実行しても `0x800706BA` が発生せず、管理者 PowerShellでも `WinGetPackage` のカタログ接続が成功するようになったら、公式の `Microsoft.VisualStudio.DSC/VSComponents` 構成へ戻す
- **Vally CLI の qs 信頼検査除外**: 利用中の npm レジストリで `qs` の公開証跡が版によって後退しており、aube の `trustPolicy=no-downgrade` が `npm:@microsoft/vally-cli` の導入を止めるため、`home/dot_config/mise/config.toml.tmpl` でこのツールに限り `trust_policy_excludes = ["qs"]` を指定する。Vally CLI の更新時に `qs` の公開者情報と証跡を確認し（[`troubleshooting.md`](../docs/troubleshooting.md#mise-install-が-aube-install-failed-failed-to-resolve-dependencies-で止まる)）、依存する版の証跡がそろったら除外を外す
- **op-ssh-sign-wsl.exe の CRLF（ADR-012）**: WSL 用 wrapper が stdout と stderr の CR を除去する。1Password が LF を出力するか、全対応 WSL で Git 2.36 以上を保証できたら wrapper と Git 設定の切替を撤去する
- **WinGet ポータブルパッケージのリンクと RedirectionGuard**: 通常権限の WinGet が `%LOCALAPPDATA%\Microsoft\WinGet\Links` に作るシンボリックリンクは、RedirectionGuard が有効なプロセス（Command Palette など一部のパッケージアプリと、そこから起動した Windows Terminal や PowerShell）から辿れず、error 448 で起動に失敗する（[microsoft/winget-cli#6454](https://github.com/microsoft/winget-cli/issues/6454)）。chezmoi など `Links` にリンクを作るパッケージを通常権限で導入・更新した後は、管理者 PowerShell で該当リンクを削除し、同じターゲットへ作り直す。mise で管理できるツールは WinGet で重複導入しない。上流で修正され、通常権限の WinGet が作ったリンクを Command Palette から起動した Windows Terminal で実行できるようになったら、この手順を撤去する
- **Command Palette から起動した Terminal への RedirectionGuard 継承**: PowerToys Command Palette は RedirectionGuard が有効な状態で起動し、そこから起動した Windows Terminal と子プロセスへ保護が継承される。保護下では通常権限で作られたジャンクションを辿れず、mise の dotnet（shared モード）、rustup、uv などが error 448 で失敗する（[microsoft/PowerToys#52355](https://github.com/microsoft/PowerToys/issues/52355)）。Command Palette のブックマークに `explorer.exe shell:AppsFolder\Microsoft.WindowsTerminal_8wekyb3d8bbwe!App` を登録し、Terminal はこのブックマークから起動する。既存の Explorer が起動を引き継ぐため、保護が継承されない。ブックマークは手動設定であり、chezmoi では管理しない。Command Palette から直接起動した Terminal の子プロセスで RedirectionGuard が無効になったら、ブックマークを削除する
- **macOS の GitHub Copilot sandbox credential-proxy CA 重複**: macOS の login Keychain に `GitHub Copilot credential proxy` の CA 証明書が登録されていると、sandbox が生成する `copilot-credential-ca-*.pem` に同じ証明書が重複して入り、LibreSSL を使う `git` と `curl` が `cert already in hash table` で失敗する（[github/copilot-cli#5794](https://github.com/github/copilot-cli/issues/5794)）。手動運用として login Keychain から CA 証明書を削除し、CLI の CA trust 案内を拒否する（手順は `docs/troubleshooting.md`）。chezmoi では管理しない。上流で CA バンドルの重複が解消され、login Keychain に CA を登録したまま sandbox 内で `curl` と `git push` が通るようになったら、この運用と `docs/troubleshooting.md` の該当節を撤去する
