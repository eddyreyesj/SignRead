"""
Smoke test for the Sign-Speak API.

Reads SIGN_SPEAK_API_KEY from the environment, sends a phrase to
/sign/generations, polls until completed, and prints the video URL
and total latency.
"""
import os
import sys
import time
import json
import urllib.request
import urllib.error

API_BASE = os.environ.get("SIGN_SPEAK_API_BASE", "https://api.sign-speak.com/v1")
API_KEY = os.environ.get("SIGN_SPEAK_API_KEY")

if not API_KEY:
    print("ERROR: SIGN_SPEAK_API_KEY is not set in the environment.")
    sys.exit(1)

headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}


def post(path, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{API_BASE}{path}", data=data, headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(path):
    req = urllib.request.Request(f"{API_BASE}{path}", headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    text = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "Hello world, this is a smoke test."
    )
    print(f"Sending phrase: {text[:60]}...")
    t0 = time.time()
    try:
        resp = post("/sign/generations", {"text": text, "plain": False})
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"HTTP {e.code} creating generation: {body}")
        sys.exit(1)

    job_id = resp.get("job_id") or resp.get("id")
    print(f"Job created: {job_id}")
    print(f"Response: {json.dumps(resp, indent=2)[:500]}")
    if not job_id:
        print("ERROR: no job_id received in response.")
        sys.exit(1)

    # Poll until completed
    timeout_s = 120
    interval_s = 1.5
    elapsed = 0.0
    while elapsed < timeout_s:
        try:
            status = get(f"/sign/generations/{job_id}")
        except urllib.error.HTTPError as e:
            print(
                f"HTTP {e.code} polling: {e.read().decode(errors='replace')}"
            )
            sys.exit(1)
        st = status.get("status") or status.get("state")
        print(f"[{elapsed:5.0f}s] status: {st}")
        if st == "completed":
            video_url = (
                status.get("video_url")
                or status.get("url")
                or status.get("output", {}).get("video_url")
                or status.get("result", {}).get("video_url")
            )
            total = time.time() - t0
            print(f"\n=== READY in {total:.1f}s ===")
            print(f"video_url: {video_url}")
            print(f"Total latency: {total:.1f}s")
            return 0
        if st in ("error", "failed"):
            print(f"ERROR in job: {json.dumps(status, indent=2)[:500]}")
            sys.exit(1)
        time.sleep(interval_s)
        elapsed += interval_s

    print(f"TIMEOUT after {timeout_s}s waiting for job to complete.")
    sys.exit(1)


if __name__ == "__main__":
    sys.exit(main())
