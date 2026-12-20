#!/usr/bin/env python3
"""Checkmk Local Check for OSCI-Betrieb Operations Lab.

Deploy to: /usr/lib/check_mk_agent/local/osci_intermediary.py (chmod +x)
Output strictly follows Checkmk's official Local Check format:
    STATE "SERVICE NAME" METRICS TEXT

Environment overrides:
    OSCI_CHECK_URL  (default: http://127.0.0.1:8080/api/checkmk)
    OSCI_TIMEOUT    (default: 3.0 seconds)
"""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    url = os.environ.get("OSCI_CHECK_URL", "http://127.0.0.1:8080/api/checkmk")
    timeout = float(os.environ.get("OSCI_TIMEOUT", "3.0"))
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            text = resp.read().decode("utf-8").strip()
            if not text:
                print('3 "OSCI Intermediary Readiness" - Empty response from check endpoint')
                return 0
            print(text)
            return 0
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f'2 "OSCI Intermediary Readiness" ready=0;1;0 Check endpoint unreachable ({url}): {exc}')
        return 0


if __name__ == "__main__":
    sys.exit(main())
