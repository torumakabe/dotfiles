# ADR-043: gitleaks pre-commit の init.templateDir 配布を廃止する

## Status

Accepted

## Context

[ADR-018](018-git-hooks-via-init-templatedir.md) は `init.templateDir` で pre-commit を配布し、[ADR-020](020-git-hooks-via-config.md) は Git 2.54 以降の設定ベースフックを加えて、テンプレートを Git 2.54 より前の配布手段として残した。

現在の管理対象端末は、macOS の Homebrew 版、Linux と WSL の git-core PPA、Windows の Git for Windows により、すべて Git 2.54 以降を使う。Dev Container も README で Git 2.54 以降を利用条件としている。テンプレートが追加で保護するのはこの条件を満たさない環境だけであり、そのために二つの起動スクリプト、同期テスト、既存リポジトリの監査関数を維持していた。

本 ADR は ADR-018 を置き換え、ADR-020 のうち `init.templateDir` との併用を廃止する。

## Decision

`init.templateDir`、テンプレート用の pre-commit、`git-hooks-audit` / `Invoke-GitHooksAudit`、二つの起動スクリプトの同期テストを廃止する。gitleaks の pre-commit は ADR-020 の設定ベースフックだけで配布する。

## Consequences

- 起動スクリプトが一つになり、更新時の同期作業がなくなる。
- Git 2.54 より前の Git ではどのリポジトリも走査されない。この状態は `chezmoi apply` 時の警告で検出する。
- 既存リポジトリにコピー済みの `.git/hooks/pre-commit` と `~/.config/git/templates/` は自動削除しない。残ったテンプレート用フックは設定ベースフックが有効なら走査を省略するため、重複走査は起きない。
