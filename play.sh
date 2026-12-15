#!/usr/bin/env bash
# Tuxemon (Mega Drive). Arrows walk; A or C talk and confirm; B run and go back; Start menu.
D="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
B="$D/../Dragon Quest 3/work/blastem-src/blastem"
[ -x "$B" ] || B=blastem
exec "$B" "$D/tuxemon.bin" "$@"
