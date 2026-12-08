#!/usr/bin/env bash
# Run from the project directory. Read the secret from the terminal when piped.
set -eu
umask 077

save_token() (
  local dir=./config token tmp
  IFS= read -rs -p 'Paste your Open Practices token and press Enter: ' token </dev/tty
  printf '\n'
  [[ "$token" =~ ^op_[A-Za-z0-9_-]+$ ]] || { echo 'Invalid token; nothing saved.' >&2; return 1; }
  mkdir -p "$dir"
  [[ ! -L "$dir" && ! -d "$dir/open-practices.json" ]] || { echo 'Expected a local config directory and a regular file.' >&2; return 1; }
  tmp=$(mktemp "$dir/.open-practices.XXXXXX")
  trap 'rm -f "$tmp"' EXIT
  printf '{"token":"%s"}\n' "$token" > "$tmp"
  mv -f "$tmp" "$dir/open-practices.json"
  printf 'Saved token to ./config/open-practices.json\n'
)
save_token
