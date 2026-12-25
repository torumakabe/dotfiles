# ADR-045: GitHub Copilot CLI sandbox の利用者設定は環境別初期値と明示設定保持で管理する

## Status

Accepted

## Context

[ADR-026](026-copilot-cli-sandbox-environment-defaults-and-explicit-setting-preservation.md) は、sandbox の初期値、設定同期の規則、MCP と LSP の扱い、uv の cache と設定ファイルの許可を 1 本で決めていた。その後、MCP は [ADR-035](035-copilot-cli-sandbox-mcp-servers.md)、uv は [ADR-036](036-windows-uv-default-sandbox-cache.md)、[ADR-038](038-windows-uv-config-readonly-grant.md)、[ADR-039](039-macos-linux-uv-config-readonly-grant.md) が変更した。ADR-035 は ADR-026 を置換したが、初期値と明示設定保持は維持したため、有効な判断が Superseded の ADR にだけ残っていた。本 ADR で ADR-026 と ADR-035 のうち有効な判断をまとめ、両者を置き換える。uv の判断は上記の各 ADR と [ADR-042](042-uv-managed-python-readonly-grant.md) が扱う。

Dev Container では bubblewrap のネスト実行を保証できない。管理設定による sandbox の強制は [ADR-044](044-copilot-sandbox-enabled-via-managed-settings.md) が扱い、本 ADR は利用者設定 `~/.copilot/settings.json` を対象とする。

## Decision

- 利用者設定に `sandbox.enabled` がない初回だけ、通常の macOS、Windows、Linux、WSL では `true`、Codespaces と Dev Container では `false` とする。コンテナの判定には `CODESPACES` と `REMOTE_CONTAINERS` を使う。
- 既存の boolean 値は同期後も維持し、boolean 以外の値は上書きせずに同期を失敗させる。
- 同期は管理対象外のキーと利用者が追加した filesystem grant を保持する。filesystem の path 配列は、未設定または null の場合だけ空配列にし、配列以外の値は書き換え前に拒否する。
- `sandboxMcpServers=true` とし、local MCP server も sandbox 内で実行する。MCP 子プロセスへ渡す環境変数の mask 対象は利用者設定で管理する。`sandboxLspServers=false` とする。

## Consequences

- `/sandbox enable` と `/sandbox disable` で利用者が選んだ値は、次回の同期でも維持される。管理設定がある環境では ADR-044 が優先する。
- コンテナで手動で有効にした場合の動作は、このリポジトリでは保証しない。
- local MCP server の process に sandbox の制限が適用される。
- LSP server は sandbox の外で動作する。
