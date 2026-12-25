# ADR-017: Windows の MSVC リンカーは CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER で明示指定する

## Status

Accepted

## Context

Windows で `cargo build`（`windows-msvc` ターゲット）は MSVC の `link.exe` を必要とする。一方、winget で導入する Coreutils for Windows (`Microsoft.Coreutils`) は、ハードリンクを作る GNU coreutils 版の `link.exe` を Machine PATH に置く。現ユーザーはこのファイルを書き換えも改名もできない。

rustc と cc クレートは、PATH 上に `link.exe` があればそれを使い、無い場合だけ vswhere.exe で MSVC を検出する。このため coreutils 版が存在するだけで誤った `link.exe` が呼ばれ、リンクエラーになる。

採らなかった方式と理由は次のとおりである。

- User PATH への追加：Windows の初期 PATH は Machine PATH が先に来るため、coreutils 版を追い越せない
- プロファイルでの `$env:Path` の書き換え：GitHub Copilot CLI のシェルは `$PROFILE` を読まない
- `.cargo/config.toml` への絶対パスの記述：MSVC ツールセットの版フォルダが Build Tools の更新で変わる
- 上流の `coreutils-manager disable`：上流も衝突を既知の不具合としている（[microsoft/coreutils#123](https://github.com/microsoft/coreutils/issues/123)）が、無効化には管理者権限が必要とみられ、このリポジトリの非昇格のユーザースコープ運用に合わない

## Decision

coreutils の `link.exe` は変更しない。Cargo の `CARGO_TARGET_<triple>_LINKER` を使い、`CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER` をユーザースコープの環境変数として設定する。

値は `vswhere.exe` で動的に解決し、`chezmoi apply` のたびに再評価する。Build Tools や vswhere が未導入でも `chezmoi apply` を止めない。Build Tools 本体と C++ ワークロードは Windows の DSC 構成で管理し、昇格はワークロードが不足するときに限る。構成は [`architecture.md`](../architecture.md#msvc-リンカー解決-windows) を参照する。

## Consequences

- coreutils の `link` コマンドは PATH 上に残り、Cargo のビルドだけが環境変数経由で MSVC のリンカーを使う
- 新規マシンでは DSC 構成を手動で適用し、UAC を承認するまで解決が効かない。復旧手順は [`troubleshooting.md`](../troubleshooting.md#windows-で-cargo-build--cargo-check-がリンクエラーになる-linkexe-が見つからない引数エラー) を参照する
- 他のプロジェクトが `.cargo/config.toml` で `CARGO_TARGET_*_LINKER` を設定している場合、環境変数が優先されて意図せず上書きする可能性がある
- 環境変数名と vswhere で探すリンカーが x64 に固定されているため、ARM64 Windows は対象外とする。ARM64 に対応するには CPU アーキテクチャ別の分岐が必要になる
