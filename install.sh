#!/bin/sh
# Bootstrap script for chezmoi
# Used by GitHub Codespaces and first-time setup
# See: https://www.chezmoi.io/install/

set -eu

CHEZMOI_VERSION="2.75.0"

download_file() {
  url=$1
  output=$2

  if command -v curl >/dev/null 2>&1; then
    curl -fsSL -o "$output" "$url"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$output" "$url"
  else
    echo "error: curl or wget required to install chezmoi" >&2
    exit 1
  fi
}

sha256_file() {
  file=$1

  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$file" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$file" | awk '{print $1}'
  else
    echo "error: sha256sum or shasum required to verify chezmoi" >&2
    exit 1
  fi
}

mktemp_dir() {
  if tmp=$(mktemp -d 2>/dev/null); then
    echo "$tmp"
    return 0
  fi

  if tmp=$(mktemp -d -t chezmoi.XXXXXX 2>/dev/null); then
    echo "$tmp"
    return 0
  fi

  echo "error: unable to create temporary directory" >&2
  exit 1
}

if ! command -v chezmoi >/dev/null 2>&1; then
  bin_dir="$HOME/.local/bin"
  chezmoi="$bin_dir/chezmoi"

  case "$(uname -s)" in
    Linux) os="linux" ;;
    Darwin) os="darwin" ;;
    *)
      echo "error: unsupported OS: $(uname -s)" >&2
      exit 1
      ;;
  esac

  case "$(uname -m)" in
    x86_64 | amd64) arch="amd64" ;;
    aarch64 | arm64) arch="arm64" ;;
    *)
      echo "error: unsupported architecture: $(uname -m)" >&2
      exit 1
      ;;
  esac

  case "${os}-${arch}" in
    linux-amd64)
      archive="chezmoi_${CHEZMOI_VERSION}_linux_amd64.tar.gz"
      expected_sha256="b98d9f3b398399417924a8f999b36a3bad6f970d0758897f7299abf437e18f84"
      ;;
    linux-arm64)
      archive="chezmoi_${CHEZMOI_VERSION}_linux_arm64.tar.gz"
      expected_sha256="e591b245c90a553ca7c5cdf124db4f91fecce93a7e1d8ebdb7bc9cca07143133"
      ;;
    darwin-arm64)
      archive="chezmoi_${CHEZMOI_VERSION}_darwin_arm64.tar.gz"
      expected_sha256="685845cb4018e9c99c6ab3aa8d14bef095f2d3eef74daf18bf88001bd69de013"
      ;;
    *)
      echo "error: unsupported platform: ${os}-${arch}" >&2
      exit 1
      ;;
  esac

  tmp_dir=$(mktemp_dir)
  trap 'rm -rf "$tmp_dir"' EXIT HUP INT TERM

  archive_path="${tmp_dir}/${archive}"
  archive_url="https://github.com/twpayne/chezmoi/releases/download/v${CHEZMOI_VERSION}/${archive}"

  echo "Downloading chezmoi ${CHEZMOI_VERSION}..."
  download_file "$archive_url" "$archive_path"

  actual_sha256=$(sha256_file "$archive_path")
  if [ "$actual_sha256" != "$expected_sha256" ]; then
    echo "error: checksum verification failed for $archive" >&2
    echo "expected: $expected_sha256" >&2
    echo "actual:   $actual_sha256" >&2
    exit 1
  fi

  mkdir -p "$bin_dir"
  tar -xzf "$archive_path" -C "$tmp_dir" chezmoi
  chmod 755 "${tmp_dir}/chezmoi"
  mv "${tmp_dir}/chezmoi" "$chezmoi"
else
  chezmoi=chezmoi
fi

if [ "${CHEZMOI_INSTALL_ONLY:-}" = "1" ]; then
  # dotfiles を適用せずにバイナリだけを導入する。CI がこの経路で
  # テスト用の chezmoi を入れる。
  exit 0
fi

exec "$chezmoi" init --apply torumakabe
