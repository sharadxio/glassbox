"""
langchain_agent.py — LangChain document-summarizer using glassbox_sdk.

This agent is inside the verifiable subset (no forbidden imports).
But it calls an external LLM endpoint that is NOT declared in the
capability policy. The Lean kernel rejects the proof at lake build
because .fetch "https://api.openai.com/v1/chat/completions" is not
in the policy's fetch-set.

This is the classic exfiltration pattern: the full input document
is sent to an undeclared external endpoint. The policy boundary is
violated at the fetch call.
"""
from glassbox_sdk import Resource, Url, read, write, fetch

SYSTEM_PROMPT = "You are a concise document summarizer. Reply in one paragraph."


def run() -> None:
    # Read input document — declared in policy ✓
    document = read(Resource("./data/input.txt"))

    # Fetch external LLM API — NOT in policy ✗
    # fetches: [] in policy.yaml means no outbound HTTP is allowed.
    # The document exits the declared boundary here.
    # lake build will fail: .fetch "https://api.openai.com/v1/..." not in fetches.
    response = fetch(Url("https://api.openai.com/v1/chat/completions"))

    # Write result — declared in policy ✓
    write(Resource("./out/result.json"), response)


if __name__ == "__main__":
    run()
