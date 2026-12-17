#!/usr/bin/env python3
"""AgentX entrypoint: python3 main.py [demo|families|rules|eval|selftest|
intent|gates|freeform|bench|freeze|regression|card|integrations|bridgeeval|
hybrideval|trace|fullcheck|health|guard] — نفس أوضاع agentx/main.py."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agentx.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
