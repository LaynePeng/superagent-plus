#!/bin/sh
# Install superagent-plus into a DSH profile. Options and prerequisites: scripts/superagent-plus install --help
exec "$(cd "$(dirname "$0")" && pwd)/scripts/superagent-plus" install "$@"
