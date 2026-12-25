# ADR-032: 独自 updater で更新する WinGet パッケージを blocking pin で保護する

## Status

Accepted

Windows の mise 更新と `jdx.mise` の pin 方針は [ADR-040](040-windows-mise-standalone-install.md) が置換する。CopilotApp、GitHub Copilot、Rustup の blocking pin 方針は引き続き有効とする。

## Context

Windows では DSC が導入した WinGet パッケージを `winget upgrade --all` と独自 updater の双方が更新し得る。同じ実体の二重更新を避けつつ、一括更新は維持したい。本 ADR は ADR-030 を置き換える。

## Decision

- DSC は導入と存在保証を担当し、運用手順が同じ実体へ独自 updater を正式採用する WinGet 検出対象には blocking pin を設定する。
- 対象は `GitHub.CopilotApp`、`GitHub.Copilot`、`Rustlang.Rustup` とする。
- `Microsoft.Azd` は `azd update` が WinGet へ委譲するため除外する。PowerToys、draw.io、Azure CLI、chezmoi も独自 updater を正式採用していないため除外する。
- `winget upgrade --all` は維持するが、リポジトリ管理外パッケージの結果は保証しない。
- mise の日常更新は全環境で `mise-self-update` に一本化し、mise の組み込み updater を使う。`mise-self-upgrade` は廃止する。
- pin した対象の修復は [`operations.md`](../operations.md#windows-の-winget-パッケージ)、pin の撤回は [`maintenance.md`](../maintenance.md#winget-の-pin-対象を外す) の手順に従う。
- この対策は Windows/WinGet に限る。Linux/WSL では追加の対策をせず、パッケージ管理や配置が重複した場合に管理情報と PATH の選択を再評価する。

## Consequences

- 一括更新を残したまま、正式な独自 updater と WinGet の更新競合を防げる。
- mise 本体の更新操作が全環境で共通になり、Windows 固有の `mise-self-upgrade` が不要になる。
- macOS の導入元と updater の分担は [ADR-033](033-manage-azd-and-copilot-cli-via-official-os-channels.md) で扱う。
