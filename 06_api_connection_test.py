#!/usr/bin/env python3
"""Basic network/API connectivity check for MotorSense M200.
Set MOTORSENSE_API_URL in the environment; never commit private URLs or IDs.
"""
import os
import requests

url = os.environ.get("MOTORSENSE_API_URL", "").strip()
if not url:
    raise SystemExit("Set MOTORSENSE_API_URL before running this test.")
try:
    response = requests.get(url, timeout=8)
    print("HTTP status:", response.status_code)
    print("Response:", response.text[:1000])
except requests.RequestException as exc:
    print("API connection failed:", exc)
