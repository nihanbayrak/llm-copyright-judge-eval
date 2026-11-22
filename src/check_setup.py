"""Check the API key setup without ever printing the key.

    COPYRIGHT_EVAL_KEYCHAIN_SERVICE=anthropic-api-key python3 src/check_setup.py

Prints only yes/no answers and a length, then makes one tiny API call.
"""

from __future__ import annotations

import os
import sys

from reviewer import load_api_key


def yes(flag: bool) -> str:
    return "yes" if flag else "NO"


def main() -> int:
    service = os.environ.get("COPYRIGHT_EVAL_KEYCHAIN_SERVICE")
    print(f"Keychain item name set:           {yes(bool(service))} ({service or '-'})")

    key = load_api_key()
    print(f"Key found in Keychain:            {yes(key is not None)}")
    if key:
        print(f"Starts with sk-ant-api:           {yes(key.startswith('sk-ant-api'))}")
        print(f"Length (a valid key is ~108):     {len(key)}")
        print(f"Contains spaces or line breaks:   {'YES (bad)' if any(c.isspace() for c in key) else 'no'}")

    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
        print(f"{name + ' set in shell:':<34}{'YES' if os.environ.get(name) else 'no'}")

    if not key:
        print("\nNo key in the Keychain under that name. Save it again with:")
        print('  security add-generic-password -U -a "$USER" -s anthropic-api-key -w')
        return 1

    import anthropic

    client = anthropic.Anthropic(api_key=key, max_retries=0)
    try:
        client.messages.create(model="claude-haiku-5-5", max_tokens=200, messages=[{"role": "user", "content": "Say OK."}])
    except anthropic.AuthenticationError:
        print("\nTest call: REJECTED (401). Anthropic does not accept this key. Create a new one at")
        print("console.anthropic.com > Settings > API Keys, then save it again with the command above.")
        return 1
    except anthropic.PermissionDeniedError:
        print("\nTest call: key accepted but not allowed (403). Check the key's workspace and the account's billing.")
        return 1
    except anthropic.APIStatusError as exc:
        print(f"\nTest call: failed with status {exc.status_code}. The key itself was accepted.")
        return 1
    except anthropic.APIConnectionError:
        print("\nTest call: could not reach the API (network problem).")
        return 1
    print("\nTest call: OK. The key works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
