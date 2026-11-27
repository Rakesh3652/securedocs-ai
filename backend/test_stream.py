# test_stream.py
# A tiny client that calls /ask/stream and prints the answer as it arrives.

import json
import httpx   # HTTP client library (like the browser, but in Python)

URL = "http://localhost:8000/ask/stream"

question = input("Question: ")

# httpx.stream(...) opens the connection and lets us read the response WHILE it's still arriving.
# timeout=120: wait up to 120 seconds before giving up.
with httpx.stream("POST", URL, json={"question": question}, timeout=120) as response:
    event = None                               # remembers the most recent "event:" line

    for line in response.iter_lines():         # read the response one line at a time, as it arrives
        if line.startswith("event: "):
            event = line[len("event: "):]      # cut off "event: " and keep the name, e.g. "token"

        elif line.startswith("data: "):
            data = json.loads(line[len("data: "):])   # cut off "data: " and turn the JSON text into a dict

            if event == "token":
                # end="" = don't add a newline after each piece. flush=True = show it on screen NOW.
                print(data["text"], end="", flush=True)

            elif event == "done":
                print("\n\nSources:")
                for s in data["sources"]:
                    print(f"  [{s['number']}] {s['source']}, page {s['page']}")
                for w in data["warnings"]:
                    print(f"  ⚠ {w}")

            elif event == "error":
                print("\nError:", data["message"])