#!/bin/sh
set -eu
app_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
export QT_QPA_PLATFORM=xcb
exec "$app_dir/GGLauncher" --steam-deck "$@"
