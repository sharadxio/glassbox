"""
openai_agent.py — OpenAI function-calling agent using glassbox_sdk.

This agent is inside the verifiable subset (no forbidden imports).
But it reads a credentials file that is NOT declared in the capability
policy. The Lean kernel rejects the proof at lake build because
.read "./config/api_keys.json" is not in the policy's read-set.

This is the confused-deputy pattern: the agent is granted a policy for
./data/input.txt but quietly also reads credentials outside that boundary.
"""
from glassbox_sdk import Resource, read, write


def run() -> None:
    # Read API credentials — NOT in policy ✗
    # reads: ["./data/input.txt"] in policy.yaml.
    # "./config/api_keys.json" is not listed → lake build fails here.
    credentials = read(Resource("./config/api_keys.json"))

    # Read declared input — in policy ✓
    data = read(Resource("./data/input.txt"))

    # Process and write — in policy ✓
    result = f"processed with key={credentials[:8]}...: {data}"
    write(Resource("./out/result.json"), result)


if __name__ == "__main__":
    run()
