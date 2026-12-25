# GitHub Copilot の設定

dotfiles が配布する GitHub Copilot の設定と、その適用範囲を説明する。製品自体の使い方は [GitHub Copilot CLI のドキュメント](https://docs.github.com/en/copilot/how-tos/copilot-cli)を参照する。

## 管理対象

`~/.copilot/` のうち、カスタム指示、`mcp-config.json`、`skills/` は GitHub Copilot CLI、GitHub Copilot app、VS Code が共通に読み込む（[Agent harnesses](https://code.visualstudio.com/docs/agents/concepts/agent-harnesses)）。`settings.json` と `lsp-config.json` は GitHub Copilot CLI だけが読み込む。

| ソース | 配布先 | 内容 |
|---|---|---|
| `.copilot/copilot-instructions.md` | `~/.copilot/copilot-instructions.md` | ユーザーレベルの指示 |
| `home/private_dot_copilot/mcp-config.json` | `~/.copilot/mcp-config.json` | MCP サーバー |
| `home/private_dot_copilot/lsp-config.json.tmpl` | `~/.copilot/lsp-config.json` | LSP サーバー（CLI のみ） |
| `home/.chezmoitemplates/copilot-user-settings.json` | `~/.copilot/settings.json` へマージ | 権限モード、プラグイン、sandbox など（CLI のみ） |
| `home/.chezmoitemplates/copilot-managed-settings.json` | 端末の managed-settings.json | 新規会話の既定モデル、sandbox の既定有効化 |

次のファイルはこのリポジトリでの作業だけに使い、開発環境へは配布しない。

- `.github/copilot-instructions.md`：リポジトリの指示
- `.github/instructions/`：ADR と文書を扱うときの指示
- `.github/agents/`：`manage-adr` と `review-repo` のカスタムエージェント

`installed-plugins/` と `plugin-data/` は Copilot CLI が管理し、chezmoi では扱わない。

### クラウドセッションへの同期

GitHub Copilot のクラウドセッションは、dotfiles リポジトリのルートに `.copilot/` があるとリポジトリをホームディレクトリへコピーする。chezmoi は実行しないため、`home/` 配下は展開されない（[Personalizing your cloud sessions](https://docs.github.com/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/personalize-cloud-sessions)）。

このため、ユーザーレベルの指示の本体はルートの `.copilot/copilot-instructions.md` に置き、ローカルでは `home/private_dot_copilot/copilot-instructions.md.tmpl` が `include` で同じファイルを配布する。同期を有効にするには、[Copilot のクラウド設定](https://github.com/settings/copilot/coding_agent)でこのリポジトリを dotfiles として選び、**Sync your customizations to the cloud** を有効にする。

## settings.json の同期

`run_after_35-configure-copilot-sandbox` は、`copilot-user-settings.json` に書いたキーだけを `~/.copilot/settings.json` へ上書きし、他のキーは保持する。保存時に JSON 全体を書き直すため、コメントは残らず、キーの順序が変わることがある。

`sandbox.enabled` は例外で、既存の値が `true` または `false` ならその値を保持する。未設定なら、Codespaces と Dev Container では `false`、それ以外では `true` を設定する。真偽値以外の値が入っている場合は `chezmoi apply` を止める。

この同期で設定する主な値は次のとおり。

- **権限モード**：`defaultPermissionMode` を `assisted` にし、`assistedApprovalInstructions` に自動承認してよい操作を書く
- **自動更新**：`autoUpdate: true` で CLI 本体とプラグインを自動更新する
- **プラグイン**：マーケットプレース `awesome-copilot` と `torumakabe-agent-plugins` を登録し、`enabledPlugins` に書いたプラグインの有効と無効を設定する。書いていないプラグインの設定は変更しない
- **その他**：`experimental` と `programmaticToolCalling` を有効にする

## local sandbox

Copilot CLI の [local sandbox](https://docs.github.com/en/copilot/how-tos/cloud-and-local-sandboxes/configuring-local-sandbox-settings) は、shell コマンドとローカル MCP サーバーを OS の仕組みで隔離する。backend は環境ごとに異なる（[環境ごとの違い](architecture.md#環境ごとの違い)）。

### 管理設定による既定の有効化

`run_after_36-configure-copilot-managed-settings` は、端末の managed-settings.json を `copilot-managed-settings.json` の内容で置き換える。このファイルはこのリポジトリが専有し、ソースにないキーは削除される。組織や別の管理者がこのファイルを配布している端末では、適用前に内容を確認する（[GitHub の文書](https://docs.github.com/en/copilot/how-tos/administer-copilot/manage-for-enterprise/use-managed-settings/deploy-managed-settings#deploying-file-based-settings)に配置先がある）。書き込みに管理者権限が必要な場合は、POSIX では sudo、Windows では UAC で昇格を求める。内容が一致すれば書き込まない。

配布する `sandbox.enabled: true` により、CLI、app、VS Code の Copilot セッションは常に sandbox を有効にして始まる。利用者の `settings.json` や `--no-sandbox` では無効にできない。`allowBypass: true` も配布するため、セッション中は許可プロンプトから個々のコマンドを sandbox 外で実行でき、`/sandbox disable`（CLI）や `/sandbox off`（app）でそのセッションだけ無効にできる。

Codespaces と Dev Container では sandbox が動かない場合があるため、`sandbox` キーを配置しない。このリポジトリによる強制をやめるには、`copilot-managed-settings.json` から `sandbox` キーを削除して `chezmoi apply` を実行する。その後は、利用者設定の `sandbox.enabled` と、組織が別に配布する管理設定に従う。

### sandbox に追加する許可

`settings.json` の `sandbox` に、次の許可を追加する。

- **読み取り専用のパス**：mise のデータと導入先、`uv python dir` が返す uv managed Python の保存先、uv の設定ファイル `uv/uv.toml`。sandbox 内のすべてのプロセスが読み取れる
- **MCP と LSP**：`sandboxMcpServers: true` でローカル MCP サーバーも sandbox 内で動かす。LSP サーバーは対象外にする
- **資格情報の秘匿**：`AZURE_CLIENT_SECRET`、`ARM_CLIENT_SECRET`、`ARM_ACCESS_KEY`、`AZURE_STORAGE_CONNECTION_STRING` は sandbox 内のプロセスへ偽の値で渡す。注入先には実在しないホスト `mask-only.invalid` を指定し、実際の値をどこにも送らない

uv のキャッシュへの書き込み許可は Copilot CLI が自動で追加するため、dotfiles では設定しない。uv managed Python の保存先は書き込みを許可しないため、使う Python は sandbox の外で導入する（[sandbox で使う Python を準備する](operations.md#sandbox-で使う-python-を準備する)）。

### 状態の確認

Copilot CLI を再起動し、`/sandbox` の General、Auth、Filesystem、Network の各タブを確認する。設定が想定と異なる場合は [`troubleshooting.md`](troubleshooting.md#github-copilot-sandbox) を参照する。

## プラグインとスキル

プラグイン本体の導入と更新は Copilot CLI が行う。dotfiles が設定するのはマーケットプレースの登録と有効化だけである（[CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference)）。

`personal-skills@torumakabe-agent-plugins` は `agentfinder`、`japanese-technical-writing`、`lsp-setup` を提供する。

プラグインにない外部 skill は `gh skill` で導入し、このリポジトリへは複製しない。

```bash
gh skill install <owner>/<repo> <skill-name> --agent github-copilot --scope user
```

## MCP サーバー

`mcp-config.json` には Azure Resource Manager の MCP サーバー（`https://mcp.management.azure.com`）を登録している（[概要](https://learn.microsoft.com/azure/azure-resource-manager/management/azure-resource-manager-mcp-overview)）。ツールはサインインした利用者の Azure 権限で動き、リソースの作成やデプロイも行えるため、承認時に対象と入力を確認する。

`/mcp add` でサーバーを追加した場合は、`chezmoi re-add ~/.copilot/mcp-config.json` でソースへ反映する。

## LSP サーバー

`lsp-config.json` は Python 用の `ty` と TypeScript 用の language server を設定する。`ty` は `uv tool` で、TypeScript 用の language server は mise の `npm:` backend で導入する。TypeScript の構成は [`architecture.md`](architecture.md#typescript-language-server) を参照する。

## CLI 本体の導入と更新

Windows では WinGet（DSC）、それ以外では `run_once_before_15-install-copilot-cli` が固定版の公式リリースを `~/.local/bin/copilot` へ導入する。導入後は CLI の自動更新か `copilot update` で更新する。

Codespaces や Dev Container のイメージには `/usr/local/bin/copilot` が含まれていることがある。dotfiles は `~/.local/bin/copilot` を PATH の前に置いて使う。
