# このリポジトリの保守

dotfiles 自体を変更する人向けに、開発環境、テスト、固定版の更新、実機での確認をまとめる。

## 開発環境

`.devcontainer/devcontainer.json` は、このリポジトリを開発するための Dev Container である。この構成自体は dotfiles を適用しない。VS Code の Dotfiles 設定を [README の Dev Container の手順](../README.md#dev-container-ローカル)に従って設定し、VS Code の「Dev Containers: Reopen in Container」で開く。起動後の操作も README の手順に従う。

`devcontainer` CLI で起動したコンテナには、VS Code の Dotfiles 設定が適用されない。また、chezmoi が Dev Container と判定するための `REMOTE_CONTAINERS` も設定されないため、CLI で dotfiles を適用する場合は `--remote-env REMOTE_CONTAINERS=true` を渡す。

## テスト

単体テストは `tests/` にあり、uv で実行する。

```bash
PYTHONDONTWRITEBYTECODE=1 uv run -m unittest discover -s tests
```

関数、alias、補完、ツール導入を変更した場合は、[プラットフォーム機能契約](architecture.md#プラットフォーム機能契約)の検査を先に実行する。

```bash
uv run -m unittest tests.test_platform_parity tests.test_mise_config -v
```

CI（`.github/workflows/test-dotfiles.yml`）は Ubuntu と Windows で全単体テストを実行する。単体テストはテンプレートや設定の静的な検査であり、各 OS での実際の動作は [実機で確認する](#実機で確認する)。

## 固定版の更新

導入スクリプトは、取得するファイルを版と SHA-256、Git のソースを commit SHA で固定する。値は次のファイルに定義する。

| ファイル | 固定する値 |
|---|---|
| `install.sh` | `CHEZMOI_VERSION` とアーキテクチャ別の SHA-256 |
| `.github/workflows/test-dotfiles.yml` | CI で使う chezmoi の Windows 用 SHA-256 |
| `home/run_once_before_20-install-mise.sh.tmpl` | `MISE_VERSION` とアーキテクチャ別の SHA-256 |
| `home/run_once_before_20-install-mise.ps1.tmpl` | Windows 用の mise の版（`MISE_VERSION` と同じ）と installer の SHA-256 |
| `home/.chezmoidata.toml` | Copilot CLI の版 `copilotCli.version`、LSP 用 TypeScript の版 |
| `home/run_once_before_15-install-copilot-cli.sh.tmpl` | Copilot CLI のプラットフォーム別 SHA-256 |
| `home/run_once_before_10-install-packages.sh.tmpl` | `AZD_VERSION`、`RUSTUP_VERSION`、各 SHA-256、Microsoft の署名鍵の fingerprint |
| `home/run_once_after_10-setup-shell.sh.tmpl` | `OH_MY_ZSH_COMMIT`、`ZSH_COMPLETIONS_TAG` と `ZSH_COMPLETIONS_COMMIT` |

更新するときは、公式に公開された SHA-256 を確認してから反映する。zsh-completions は、タグが指す commit の完全な SHA を確認し、`ZSH_COMPLETIONS_TAG` と `ZSH_COMPLETIONS_COMMIT` を同時に更新する。

固定版の変更は新しい端末で導入される版を決めるだけで、導入済みの端末のツールは更新しない。導入済みの端末では [`operations.md`](operations.md#更新コマンドの一覧) の各コマンドで更新する。変更後は、対象の OS とアーキテクチャの新しい環境で導入を確認する。

シェルスクリプトの構文は次で検査する。テンプレートの行を除いてから渡す。

```bash
shellcheck install.sh
for f in home/run_once_*.sh.tmpl; do
  sed '/^[[:space:]]*{{/d' "$f" | bash -n || echo "NG: $f"
done
```

## 回避策の管理

上流の不具合に対する回避策と、それを外す条件は [リポジトリの指示](../.github/copilot-instructions.md#ワークアラウンド定期チェック対象) に一覧がある。条件を満たした回避策は、実装、テスト、文書から合わせて削除する。

### Windows mise PATH のワークアラウンド撤去

`run_onchange_after_15-mise-sync-tools.ps1.tmpl` の User PATH 同期を削除する。既存の端末から同期済みのエントリを消すため、`~\.local\state\chezmoi-dotfiles\mise-windows-user-paths.txt` に記録したエントリと state file を削除する移行処理を加える。記録にない User PATH のエントリは残す。全端末へ適用した後に、移行処理も削除する。

### WinGet の pin 対象を外す

blocking pin の対象をやめるときは、2 段階で変更する。`reference/windows/configuration.dsc.yaml` の管理対象から項目を消すだけでは、既存の端末に pin が残る。

1. 対象の項目を `Pinned = $false` に変更し、各端末で DSC を適用して pin を外す
2. 全端末へ適用した後に、別の変更で項目を管理対象から削除し、`docs/operations.md` の表を更新する

## 実機で確認する

Copilot sandbox、PATH、導入スクリプトの変更は、対象の環境の対話ターミナルで確認する。Windows から `wsl.exe` や `docker exec` で実行した結果は、PATH、TTY、ログインシェルが実際の利用時と異なる。

### 手順

1. chezmoi のソースリポジトリで、確認するブランチに切り替える。未コミットの変更があれば先に退避する
2. 全単体テストを実行する
3. `chezmoi diff` で差分を確認し、`chezmoi apply` を実行する
4. Copilot CLI を起動し、`/sandbox` の General、Auth、Filesystem、Network の各タブを確認する
5. sandbox が有効なセッションで `uv run --no-project --managed-python python -c "import sys; print(sys.executable)"` を実行し、`uv python dir` の保存先の Python が使われることを確認する。sandbox が無効な環境では、確認の間だけ `/sandbox enable` を実行する
6. 利用者設定の保持を確認する。CLI を終了し、`~/.copilot/settings.json` の `sandbox.enabled` を現在と逆の真偽値に書き換えてから `chezmoi apply` を実行し、書き換えた値が残っていることを `jq .sandbox.enabled ~/.copilot/settings.json` で確認する
7. 管理設定を配置する環境では、`/sandbox disable` の後に新しいセッションを始めると、sandbox が再び有効になることを確認する
8. 確認が済んだら、`sandbox.enabled` を元の値に戻す

### 環境ごとの期待値

| 環境 | `sandbox.enabled` の初期値 | 追加で確認すること |
|---|---|---|
| macOS | `true` | backend の表示（Seatbelt） |
| Linux、WSL2 | `true` | [bubblewrap の確認コマンド](troubleshooting.md#linux-で-sandbox-内のコマンドが失敗する)が成功する |
| Windows | `true` | `readonlyPaths` に `uv python dir` の保存先とリンク先が含まれる |
| Codespaces、Dev Container | `false` | `chezmoi data` の `codespaces` または `devcontainer` が `true`。bubblewrap の確認は記録だけで、成否を問わない |

失敗した場合は、実行したコマンド、終了コード、標準エラー、`/sandbox` の表示を残す。認証情報や環境変数の値は記録しない。
