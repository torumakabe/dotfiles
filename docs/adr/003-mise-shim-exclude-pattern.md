# ADR-003: mise shim symlink は除外パターン方式にする

## Status

Accepted

## Context

ADR-002 で mise shim を `~/.local/bin` に symlink する方針を採用したが、当初は allowlist 方式（リンクするツール名を明示列挙）だった。mise で管理するツールが増えるたびにリストを更新する必要があり、追従漏れが頻発した。

一方で、言語ランタイム本体を `~/.local/bin` へリンクすると、同ディレクトリを優先するアプリケーションが意図しない版を使うおそれがある。実行可能な補助ファイルもリンク対象ではない。Rust は ADR-016 により mise の管理外であり、`cargo` や `rustc` の shim は生成されない。

## Decision

allowlist をやめ、shim ディレクトリを自動走査して 2 段階の exclude を使う:

- 完全一致の除外: ランタイム本体など、リンクしない名前
- ワイルドカードの除外: 実行可能な補助ファイル

これ以外は全て `~/.local/bin` にリンクする。除外対象の定義箇所は [`architecture.md`](../architecture.md#macos-gui-アプリ経由の-path-注入) を参照する。

## Consequences

- mise で新ツールを追加しても設定変更不要
- 誤リンクは除外対象の更新で対処（リストが短く済む）
- 新種のファイル（例: 新しい拡張子）が shim ディレクトリに出現した場合はワイルドカードの除外を拡張する運用になる
