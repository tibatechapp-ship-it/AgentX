#!/usr/bin/env bash
# CI gate for AgentX — Phase 0 of the development plan.
# Runs the full acceptance chain and fails (non-zero) on any regression:
# unit tests, engine-vs-baseline eval, bridge routing, hybrid suite,
# trace writing, and the family-registry size.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "==> AgentX fullcheck (CI gate)"
python3 main.py fullcheck
