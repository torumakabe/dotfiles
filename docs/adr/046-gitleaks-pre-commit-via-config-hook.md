# ADR-046: gitleaks の pre-commit は Git 2.54 以降の設定ベースフックだけで配る

## Status

Accepted

## Context

gitleaks の pre-commit は、リポジトリの作成時期に依存せずに適用し、repo-local の hook マネージャと共存し、無効な状態を利用者に見えるようにする必要がある。検討した方式は次のとおりである。

- `init.templateDir` によるコピー：作成後のリポジトリと、hook マネージャが `pre-commit` を置き換えたリポジトリを保護できない
- global の `core.hooksPath`：hook マネージャが共有ディレクトリへ書き込み、無関係なリポジトリに影響する
- Git 2.54 の設定ベースフック：`$GIT_DIR/hooks` と別の層で加算的に実行されるが、それより前の Git は設定を警告なく無視する

[ADR-020](020-git-hooks-via-config.md) は設定ベースフックと `init.templateDir` を併用し、[ADR-043](043-retire-init-templatedir-git-hook.md) が全管理対象端末で Git 2.54 以降を使うことを理由に併用を廃止した。本 ADR は有効な判断をまとめ、ADR-020 を置き換える。

## Decision

- global gitconfig に設定ベースの `pre-commit` フック `dotfiles-gitleaks` を登録し、gitleaks を起動する。`init.templateDir` と global の `core.hooksPath` は使わない。
- 管理対象の端末には、このリポジトリが Git 2.54 以降を用意する。Codespaces と Dev Container では Git 2.54 以降のイメージを利用条件とし、イメージ内の Git は置き換えない。
- フックが有効でない状態は環境の適用時に検出して警告する。適用は失敗させず、出所を特定できない Git は変更しない。

OS ごとの Git の導入元と検出の仕組みは [`architecture.md`](../architecture.md#git-pre-commit-フック)、復旧は [`troubleshooting.md`](../troubleshooting.md#設定ベースフックが全リポジトリで動いていない) を参照する。

## Consequences

- 既存のリポジトリや repo-local の hook マネージャを使うリポジトリでも、設定ベースフックが有効なら gitleaks が起動する。repo-local の hook の実行は妨げない。
- Git 2.54 より前の Git では、どのリポジトリも走査されない。この状態は適用時の警告で知らせる。
- 実行する場所ごとに異なる Git が選ばれる環境では、保護の有無も場所ごとに異なり得る。shell 設定を読まない GUI アプリが選ぶ Git は保証しない。
- 起動スクリプトが欠落していると commit を拒否する。gitleaks 本体が見つからない場合は警告して commit を許可するため、走査の実施を常には保証しない。
- `--no-verify` でフックを回避できる。このフックは誤操作の早期検出が目的であり、意図的な持ち出しは GitHub の secret scanning と push protection で防ぐ。
