#!/usr/bin/env python3
"""Delete one of the owner's own LinkedIn posts, on explicit confirmation."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from social_publishers import linkedin


def main():
    post = os.environ.get("LINKEDIN_POST", "").strip()
    confirm = os.environ.get("LINKEDIN_CONFIRM_DELETE", "").strip().lower()
    if confirm != "true":
        print("LinkedIn: SAFE STOP -> delete confirmation is not true")
        raise SystemExit(1)
    urn = linkedin.post_urn(post)
    endpoint = linkedin.delete(urn)
    print(f"LinkedIn: DELETED -> {urn} via {endpoint}")


if __name__ == "__main__":
    main()
