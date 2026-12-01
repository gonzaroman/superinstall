#!/bin/sh
# Publishes a new SuperInstall version on GitHub Releases.
# Existing installations (1.1.0 or later) will see the update banner when they open the app.
#
# Before running it:
#   1. Bump the number in the VERSION file (e.g. 1.1.0 -> 1.2.0), commit and push.
#   2. Build the package on Debian/Ubuntu/Zorin:  ./build-deb.sh
#   3. Run:  ./release.sh  [notes.md]      (without notes, GitHub generates them from the commits)
#
# Requires the gh CLI, logged in (gh auth login).
set -eu

cd "$(dirname "$0")"
VERSION=$(tr -d ' \n' < VERSION)
ETIQUETA="v$VERSION"
DEB="dist/superinstall_${VERSION}_all.deb"

command -v gh >/dev/null || { echo "gh (GitHub CLI) not found: https://cli.github.com"; exit 1; }
[ -f "$DEB" ] || { echo "$DEB does not exist. Build it first with ./build-deb.sh"; exit 1; }
if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "There are uncommitted changes. Commit and push before publishing."; exit 1
fi
if gh release view "$ETIQUETA" >/dev/null 2>&1; then
    echo "Version $ETIQUETA is already published. Bump the number in VERSION."; exit 1
fi

ULTIMA=$(gh release view --json tagName -q .tagName 2>/dev/null || echo "none")
echo "Latest published: $ULTIMA  ->  new: $ETIQUETA"
printf "Publish %s? [y/N] " "$ETIQUETA"
read -r RESPUESTA
[ "$RESPUESTA" = "y" ] || [ "$RESPUESTA" = "Y" ] || { echo "Cancelled."; exit 1; }

if [ $# -ge 1 ] && [ -f "$1" ]; then
    gh release create "$ETIQUETA" "$DEB" --title "SuperInstall $ETIQUETA" --notes-file "$1" --target "$(git rev-parse HEAD)"
else
    gh release create "$ETIQUETA" "$DEB" --title "SuperInstall $ETIQUETA" --generate-notes --target "$(git rev-parse HEAD)"
fi
echo "Published. Users with SuperInstall 1.1.0 or later will see the update banner when they open the app."
