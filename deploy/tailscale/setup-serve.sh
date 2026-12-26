#!/usr/bin/env bash
set -euo pipefail
tailscale serve --bg http://127.0.0.1:8787
tailscale serve status
