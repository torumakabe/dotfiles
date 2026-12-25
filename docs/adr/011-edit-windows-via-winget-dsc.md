# ADR-011: Microsoft Edit は Windows のみ winget/DSC で管理する

## Status

Accepted

## Context

`edit`（Microsoft Edit）は当初 mise (aqua:microsoft/edit) で Windows と Linux 向けに管理していたが、次の状況がある。

- macOS 向けのプリビルドバイナリは提供されていない
- Linux では実用上利用しておらず、mise で管理する動機が薄い
- Windows では winget に `Microsoft.Edit` が公開されており、このリポジトリの GUI とコンソールアプリは既に DSC 構成で管理している

mise はクロスプラットフォームでそろえる CLI ランタイムの版管理に限り、Windows 固有のコンソールと GUI のアプリは DSC で管理する方が運用の手間が少ない。

## Decision

`edit` は mise で管理せず、Windows に限り winget/DSC (`Microsoft.Edit`) で管理する。Linux と macOS では管理しない。

## Consequences

- Windows での導入と更新の手段が、他の GUI と CLI のアプリ（PowerShell、Git、GitHub CLI など）と一貫する
- mise lockfile に edit が含まれず、mise の対象が CLI ランタイムに限られる
- Linux で edit が必要になった場合は、導入手段を選び直す
- Windows の DSC と更新手段の責務分離は ADR-032 に従う
