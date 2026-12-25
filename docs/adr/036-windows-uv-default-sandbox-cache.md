# ADR-036: Windows GitHub Copilot sandbox は標準 uv cache を使う

## Status

Accepted

## Context

ADR-031 で導入した専用 cache、環境変数、PowerShell command rewrite は不要になったため、
Windows も GitHub Copilot CLI が管理する uv の既定 cache を使う。本 ADR で ADR-031 を置き換える。

## Decision

Windows も GitHub Copilot CLI が管理する uv 既定 cache を使う。旧専用 cache に関する既存の data、環境変数、filesystem grant は保持する。

## Consequences

- Windows の uv 既定 cache 用の専用 grant、環境変数、command rewrite は不要になる。
- mise shim の解決は cache の書き込み許可とは別の問題として扱う。
- uv 管理 Python root の読み取り許可は ADR-042 で扱う。
