#!/bin/sh
out="${GUARDED_HEADLESS_USAGE_FILE:-${XDG_STATE_HOME:-$HOME/.local/state}/guarded-headless/usage.json}"
mkdir -p "$(dirname "$out")" || exit 0
jq -ce 'select(.rate_limits.five_hour.used_percentage != null) | {captured_at: (now | floor), rate_limits: {five_hour: .rate_limits.five_hour}}' > "$out.tmp.$$" 2>/dev/null \
  && mv "$out.tmp.$$" "$out" || rm -f "$out.tmp.$$"
exit 0
