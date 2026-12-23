# ADR-043: GitHub Copilot の新規セッションをエンタープライズ管理設定で sandbox 有効にする

## Status

Accepted

## Context

GitHub Copilot CLI の sandbox は、利用者設定 `~/.copilot/settings.json` の `sandbox.enabled` で既定値を管理している（[ADR-026](026-copilot-cli-sandbox-environment-defaults-and-explicit-setting-preservation.md) の環境別初期値と明示設定保持を [ADR-035](035-copilot-cli-sandbox-mcp-servers.md) が維持）。GitHub Copilot app の sandbox はリポジトリまたはローカルフォルダー単位の設定で、既定はオフである。リポジトリ横断の既定値を指定する利用者設定はなく、CLI と app の設定は互いに反映されない。

エンタープライズ管理設定の `sandbox` は既定値として扱われず、制限が強い方向へ合成される最低限の制限になる。`enabled: true` は、利用者設定の `false`、CLI の `--no-sandbox`、app のリポジトリ設定では解除できない。実効の `allowBypass` が true なら、セッション単位の無効化と、許可プロンプトによるコマンド単位の sandbox 外実行は使える。セッション単位の無効化は保存されない。[ADR-025](025-copilot-cli-sandbox-user-level-default.md) は managed settings による強制を不具合時の回避手段がないとして採用しなかったが、このバイパスが回避手段になる。

runtime は managed の `allowBypass` を false のときだけ上書きに使い、未指定なら利用者側の値を残す。一方 app は managed の `allowBypass` が未指定なら false とみなし、セッション内の無効化操作をロックする。

ファイル配置方式の `enabled: true` は、sandbox を利用できないホストでも有効のまま維持される。`failIfUnavailable` が未指定ならセッションは開始するが、sandbox 下の shell command はすべて失敗する。

以上は 2026-12-23 時点の app と runtime のソース読解、および macOS、Windows、WSL、Codespaces の実機での確認に基づく。

## Decision

ファイル配置方式の managed-settings.json に `"sandbox": { "enabled": true, "allowBypass": true }` を配置し、GitHub Copilot CLI、GitHub Copilot app、VS Code の Copilot harness で新しいセッションを sandbox 有効で開始させる。`allowBypass` は app の解釈に合わせて明示する。managed-settings.json はこのリポジトリが専有し、既存の内容とマージせずにファイル全体を置き換える。配布元から外したキーが端末に残らないようにするためである。

Codespaces と Dev Container では `sandbox` キーを配置せず、ADR-026 の利用者設定の初期値 `false` に委ねる。利用者設定 `sandbox.enabled` の同期と明示値の保持は ADR-026 のとおり継続する。

## Consequences

- Codespaces と Dev Container 以外では、利用者設定の `sandbox.enabled: false` は効果を持たない。恒久的に無効にするには、このリポジトリの配布元から `sandbox` キーを削除して `chezmoi apply` を実行する。書き込みには root 権限を伴う。
- 端末の managed-settings.json にこのリポジトリ以外が書いた値は、次回の `chezmoi apply` で失われる。
- 管理設定は端末全体に適用され、このリポジトリ以外の作業のセッションにも及ぶ。
- 管理設定がある端末では VS Code の Claude と Codex harness が無効になる。この制約は既存の `model` と `fusionTier` の配布で既に生じている。
- VS Code での managed sandbox の強制は Preview 扱いの可能性がある。
