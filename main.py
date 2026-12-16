#!/usr/bin/env python3
"""AgentX entrypoint: python3 main.py [demo|families|rules|eval|selftest|integrations|fullcheck|health|guard]."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agentx.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
