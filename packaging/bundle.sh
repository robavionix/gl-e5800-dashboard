#!/bin/sh
# Packs glscreen for GL-Link to install: gl-link-screen.tar.gz, with VERSION (the commit).
#   packaging/bundle.sh [out.tar.gz]
set -eu
cd "$(dirname "$0")/.."
out=${1:-build/gl-link-screen.tar.gz}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/gl-link-screen" "$(dirname "$out")"
cp -R glscreen "$tmp/gl-link-screen/"
find "$tmp" -name __pycache__ -prune -exec rm -rf {} +
cp packaging/gl-link-screen.init packaging/run.sh packaging/toggle.sh packaging/REQUIRES "$tmp/gl-link-screen/"
chmod 755 "$tmp/gl-link-screen/"*.sh "$tmp/gl-link-screen/gl-link-screen.init"
v=$(git describe --always --dirty 2>/dev/null || echo dev)
printf '%s\n' "$v" > "$tmp/gl-link-screen/VERSION"
COPYFILE_DISABLE=1 tar -czf "$out" -C "$tmp" gl-link-screen
echo "$out ($v, $(wc -c < "$out" | tr -d ' ') bytes)"
