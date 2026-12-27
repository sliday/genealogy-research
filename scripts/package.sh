#!/usr/bin/env sh
# Rebuild the distributable zip (Claude Code .skill packaging). Other runtimes copy the directory.
set -eu
cd "$(dirname "$0")/.."
out="$PWD/genealogy-research.skill"
rm -f "$out"
# A link gives each file the folder name genealogy-research/, whatever this checkout is called.
tmp=$(mktemp -d)
ln -s "$PWD" "$tmp/genealogy-research"
(
  cd "$tmp"
  zip -qr "$out" genealogy-research/SKILL.md genealogy-research/CHANGELOG.md genealogy-research/references \
    genealogy-research/assets genealogy-research/scripts/*.py
)
rm "$tmp/genealogy-research"
rmdir "$tmp"
unzip -l genealogy-research.skill | tail -1
