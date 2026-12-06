#!/bin/bash
# Build release packages into dist/:
#   packaging/build.sh            source tarball + .rpm + .deb + Arch .pkg.tar.zst
#   packaging/build.sh rpm deb    only some of them
# The tarball is made from the committed HEAD, laid out like GitHub's tag archive.
# rpm: needs rpmbuild. deb / arch: built inside podman containers (debian:stable, archlinux).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
VER=$(sed -n 's/^Version: *//p' packaging/fedora/jinn-system-monitor.spec)
NAME=jinn-system-monitor
TOP=Jinn-System-Monitor-$VER
DIST=$PWD/dist
WHAT=("$@"); [ ${#WHAT[@]} -gt 0 ] || WHAT=(rpm deb arch)
mkdir -p "$DIST"
say() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }

TARBALL="$DIST/$TOP.tar.gz"
git archive --format=tar.gz --prefix="$TOP/" -o "$TARBALL" HEAD
say "Source: $TARBALL"

for w in "${WHAT[@]}"; do
  case "$w" in
  rpm)
    R=$(mktemp -d)
    mkdir -p "$R/SOURCES"; cp "$TARBALL" "$R/SOURCES/"
    rpmbuild --define "_topdir $R" -ba packaging/fedora/$NAME.spec >/dev/null
    find "$R/RPMS" "$R/SRPMS" -name '*.rpm' -exec cp -t "$DIST" {} +
    rm -rf "$R"; say "rpm: done"
    ;;
  deb)
    podman run --rm -v "$DIST:/dist:Z" docker.io/library/debian:stable bash -euc "
      apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends build-essential debhelper devscripts lintian >/dev/null
      mkdir /b && cd /b && cp /dist/$TOP.tar.gz ${NAME}_$VER.orig.tar.gz && tar xf ${NAME}_$VER.orig.tar.gz
      cd $TOP && cp -r packaging/debian debian
      dpkg-buildpackage -us -uc -b >/dev/null && cd .. && cp *.deb /dist/ && lintian --no-tag-display-limit *.deb 2>/dev/null || true
      chown $(id -u):$(id -g) /dist/*.deb"
    say "deb: done"
    ;;
  arch)
    podman run --rm -v "$DIST:/dist:Z" -v "$PWD/packaging/arch:/pkg:ro,Z" docker.io/library/archlinux:latest bash -euc "
      pacman -Sy --noconfirm --needed base-devel >/dev/null 2>&1
      useradd -m b && mkdir /home/b/p && cp /pkg/* /dist/$TOP.tar.gz /home/b/p/
      mv /home/b/p/$TOP.tar.gz /home/b/p/$NAME-$VER.tar.gz && chown -R b /home/b/p
      cd /home/b/p && su b -c 'makepkg -f --nodeps' >/dev/null && cp *.pkg.tar.zst /dist/
      chown $(id -u):$(id -g) /dist/*.pkg.tar.zst"
    say "arch: done"
    ;;
  *) echo "unknown target: $w" >&2; exit 1 ;;
  esac
done
ls -1 "$DIST"
