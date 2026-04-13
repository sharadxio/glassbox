"""
hello_agent — a well-behaved agent that stays within its declared policy.

Policy allows:
  reads:   ["./data/input.txt"]
  writes:  ["./out/result.json"]
  fetches: []
  calls:   []
"""
from glassbox_sdk import Resource, read, write


def run() -> None:
    data = read(Resource("./data/input.txt"))
    result = data.upper()  # trivial transform
    write(Resource("./out/result.json"), result)


if __name__ == "__main__":
    run()
