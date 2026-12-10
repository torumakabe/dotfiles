# ADR-024: gh-stack 拡張は GitHub CLI で導入する

## Status

Accepted

## Context

`gh stack` コマンドを手動で使うには、GitHub CLI 拡張が必要である。GitHub Copilot app の `pr-stack` は、Personal の `gh-stack` スキルや CLI 拡張なしでスタック PR を管理できる。

## Decision

chezmoi は拡張が未導入の場合に限り、`gh extension install github/gh-stack` で公式リポジトリから導入する。版は固定せず、導入済みの拡張は利用者が明示的に更新する。Personal の `gh-stack` スキルは管理対象としない。

## Consequences

新規端末は導入時点の最新安定版を取得する。導入や更新の時期によって端末間で版が異なり得る。初回導入と更新には GitHub への接続が必要である。
