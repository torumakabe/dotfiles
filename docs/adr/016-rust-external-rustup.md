# ADR-016: Rust は全 OS で外部 rustup 管理とする (mise 管理から除外)

## Status

Accepted

## Context

mise の rust shim は呼び出し時に `RUSTUP_TOOLCHAIN` 環境変数を強制注入する。rustup のツールチェーン優先順位は「環境変数 > rust-toolchain.toml > default」のため、mise 経由の cargo/rustc はプロジェクトの `rust-toolchain.toml` を常に無視して上書きしてしまう。

これは特定プロジェクト固有ではなく、`rust-toolchain.toml` を使う全プロジェクトに共通する構造的問題であり、mise で `rust = "latest"` を管理する限り解消できない。

ADR-009 は Windows 限定で「外部 rustup が既に存在する」ことを前提にした設計（mise の rust home を分離）を採用しており、この非対称性を既に部分的に前提としていた。本 ADR で ADR-009 を置き換える。

## Decision

全 OS (macOS/Linux/Windows) で `rust` を mise の `[tools]` で管理しない。rust toolchain の解決は公式 rustup + `rust-toolchain.toml` のネイティブ解決に一本化する。

導入は macOS/Linux では固定した公式 `rustup-init` を SHA-256 検証して実行し、Windows では winget (`Rustlang.Rustup`) で行う。

## Consequences

- `rust-toolchain.toml` を持つプロジェクトのバージョン固定が正しく機能するようになる
- mise lockfile が rust バージョンを追跡しなくなる。更新は rustup で個別に行う（[`operations.md`](../operations.md#rust-toolchain-の更新)）
- ADR-009 が対処していた Windows 固有の mise/rustup home 分離の複雑さが不要になる
- 新規マシンでは rustup を mise のツール導入より前に導入する
- Windows の `Rustlang.Rustup` と rustup updater の競合防止は ADR-032 に従う
