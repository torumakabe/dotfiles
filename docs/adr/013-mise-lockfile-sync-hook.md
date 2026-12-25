# ADR-013: mise lockfile 変更時に install と実行パスを同期する

## Status

Accepted

## Context

mise の lockfile が更新されても、ローカルの install、shim、実行パスは自動では更新されない。Windows の非対話プロセスで mise shim を User PATH に置くと、shim の解決や auto-install に依存し、lockfile と実体の不整合が起きやすい。

lockfile は chezmoi が配布するため、lockfile を適用した直後に install と実行パスを同期すれば、非対話プロセスも導入済みの実体を直接実行できる。

## Decision

chezmoi の同期スクリプトは、lockfile の hash 変更時にツールの導入と shim の再生成を行う。Windows では、版が同じでも設定によって mise の導入先が変わるため、生成した mise 設定の hash が変わった場合も同期する。両方が成功した後に、mise が返すツールの実体ディレクトリを User PATH の先頭へ同期し、mise shim ディレクトリは永続 PATH に置かない。

PATH の同期では、前回管理した実体ディレクトリと旧 mise shim ディレクトリだけを置き換え、利用者が管理する他の PATH entry は保持する。導入、shim の再生成、実体ディレクトリの検証に失敗した場合は PATH を更新せず、`chezmoi apply` を失敗させる。管理対象の追跡方法は [`architecture.md`](../architecture.md#mise-shims-の制約) を参照する。

## Consequences

- lockfile、install marker、shim、Windows の非対話プロセス用 PATH が一括で更新される。
- Windows の非対話プロセスは shim や auto-install を介さず導入済み実体を実行する。
- tool の追加、削除、version 変更で不要になった管理対象 directory を除去できる。
- lockfile 変更時は install と PATH 同期の時間が `chezmoi apply` に加わる。
- Windows の実体 directory 同期は GitHub Copilot sandbox の shim 解決失敗に対する暫定措置であり、
  撤去条件は [ワークアラウンド一覧](../../.github/copilot-instructions.md#ワークアラウンド定期チェック対象)、
  清掃手順は [`operations.md`](../operations.md#windows-mise-path-のワークアラウンド撤去) で管理する。
