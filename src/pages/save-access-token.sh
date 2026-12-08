bash -ec '
umask 077
dir="${XDG_CONFIG_HOME:-$HOME/.config}/open-practices"
IFS= read -rs -p "Paste your Open Practices token and press Enter: " token
printf "\n"
[[ "$token" =~ ^op_[A-Za-z0-9_-]+$ ]] || { echo "Invalid token; nothing saved." >&2; exit 1; }
mkdir -p "$dir"
tmp=$(mktemp "$dir/.token.XXXXXX")
cleanup() { rm -f "$tmp"; }
trap cleanup EXIT
printf "%s\n" "$token" > "$tmp"
mv -f "$tmp" "$dir/token"
printf "Saved token to %s/token\n" "$dir"
'
