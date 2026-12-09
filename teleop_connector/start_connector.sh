#!/usr/bin/env bash
# Start the connector with the CloudXR environment loaded. Extra arguments go to the connector.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -f "$HOME/.cloudxr/run/cloudxr.env" ] && source "$HOME/.cloudxr/run/cloudxr.env"
export PYTHONPATH="$here/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$here/.venv/bin/python" -m teleop_connector "$@"
