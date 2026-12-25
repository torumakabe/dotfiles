# ADR-022: pnpm は corepack ではなく mise で直接管理する

## Status

Accepted

## Context

mise が管理していた Node 関連ツールは `node = "lts"` のみで、pnpm / yarn は node に同梱される corepack を mise の同期処理で有効化して供給していた。

Node.js 25 で Corepack の同梱が廃止された（nodejs/node [PR #57617](https://github.com/nodejs/node/pull/57617) `build: stop distributing Corepack`、[PR #59835](https://github.com/nodejs/node/pull/59835) `build: remove corepack from release tarballs`。いずれも `CHANGELOG_V25.md` に記載）。`node = "lts"` が Node 26 LTS へ上がった時点で corepack は恒久的に失われ、pnpm の供給が黙って途絶える。

## Decision

corepack への依存をやめ、pnpm を mise で直接管理する。

- mise の設定で `pnpm = "latest"` を指定する（backend は既定の `aqua:pnpm/pnpm`）。
- mise の同期処理で corepack を有効化しない。
- pnpm の shim を `~/.local/bin` へのリンクから除外する。npm / npx を除外しているのと同じ理由で、`~/.local/bin` 経由に予期せぬバージョンが拾われる副作用を避ける（ADR-003）。
- pnpm の版と対象プラットフォームは mise lockfile で管理する（ADR-021）。

corepack 前提を維持して今回のエラー箇所だけを塞ぐ案は、Node 26 LTS への更新時に同じ問題が再発するため採らない。yarn も mise 管理に加える案は、リポジトリに yarn の利用実績がなく lockfile と install の対象を増やす費用に見合わないため見送る。必要になった時点で `aqua:yarnpkg/berry` 等を追加する。

## Consequences

- pnpm のバージョンが lockfile で固定され、`mise install` の provenance 検証（github-attestations）の対象になる。
- corepack が消えても pnpm の供給は影響を受けない。
- yarn / pnpx / yarnpkg は提供されなくなる。
