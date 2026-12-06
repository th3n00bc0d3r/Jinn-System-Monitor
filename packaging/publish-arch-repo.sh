#!/bin/bash
# Add dist/*.pkg.tar.zst to the signed pacman repo "jinn" on the gh-pages branch and push it.
# Needs the repo signing key in your GPG keyring, podman, and push access.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
KEY=${KEY:-2067C89A3FA3BC4E207D24E5937FFFCAE15F157A}
URL=$(git remote get-url origin)
W=$(mktemp -d); trap 'podman unshare rm -rf "$W"' EXIT
git clone -q --depth 1 -b gh-pages "$URL" "$W/p"; R=$W/p/arch
cp dist/*.pkg.tar.zst "$R/"
for f in "$R"/*.pkg.tar.zst; do [ -f "$f.sig" ] || gpg --batch --yes -u "$KEY" --detach-sign --no-armor "$f"; done
rm -f "$R"/jinn.db "$R"/jinn.files
podman run --rm -v "$R:/r:Z" docker.io/library/archlinux:latest bash -c 'cd /r && repo-add -q -n -R jinn.db.tar.gz *.pkg.tar.zst'
podman unshare chown -R 0:0 "$R"
cd "$R"; for f in jinn.db jinn.files; do rm -f "$f"; cp "$f.tar.gz" "$f"; done
for f in jinn.db jinn.files jinn.db.tar.gz jinn.files.tar.gz; do gpg --batch --yes -u "$KEY" --detach-sign --no-armor "$f"; done
cd "$W/p"; git add -A; git commit -qm "Update Arch repo"; git push -q origin gh-pages
echo "Arch repo updated."
