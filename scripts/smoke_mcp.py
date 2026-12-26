"""Live Streamable HTTP MCP smoke test; uses synthetic data only."""
import argparse
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL = os.environ.get("KB_SMOKE_URL", "http://127.0.0.1:8765/mcp")
REPO = "repo:ci/synthetic/ledger"
TICKET = "ticket:ci/CI-1"

class Client:
    def __init__(self, token):
        self.token = token
        self.session = None
        self.version = None
        self.counter = 0

    def send(self, method, params=None, notification=False):
        self.counter += 1
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notification:
            payload["id"] = self.counter
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.token is not None:
            headers["Authorization"] = "Bearer " + self.token
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        req = Request(URL, data=json.dumps(payload).encode(), headers=headers, method="POST")
        with urlopen(req, timeout=15) as response:
            self.session = response.headers.get("Mcp-Session-Id") or self.session
            if notification:
                if response.status not in (200, 202, 204):
                    raise RuntimeError("Unexpected notification status")
                return None
            if "text/event-stream" in response.headers.get("Content-Type", ""):
                event = []
                for line in response:
                    line = line.decode().rstrip("\r\n")
                    if line.startswith("data:"):
                        event.append(line[5:].lstrip())
                    elif not line and event:
                        message = json.loads("\n".join(event))
                        event = []
                        if message.get("id") == self.counter:
                            break
                else:
                    raise RuntimeError("No MCP response event")
            else:
                message = json.load(response)
        if "error" in message:
            raise RuntimeError("MCP RPC error: " + str(message["error"]))
        return message["result"]

    def initialize(self):
        result = self.send("initialize", {"protocolVersion": "2025-03-26",
            "capabilities": {}, "clientInfo": {"name": "ci-smoke", "version": "1"}})
        self.version = result["protocolVersion"]
        self.send("notifications/initialized", notification=True)

    def call(self, name, arguments):
        result = self.send("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise RuntimeError("MCP tool failed: " + name)
        text = next(item["text"] for item in result["content"] if item["type"] == "text")
        return json.loads(text)

def wait_for_auth():
    for _ in range(30):
        try:
            Client(None).initialize()
        except HTTPError as error:
            if error.code == 401:
                return
            raise
        except (URLError, TimeoutError, ConnectionError):
            time.sleep(1)
        else:
            raise RuntimeError("Unauthenticated MCP request succeeded")
    raise RuntimeError("Gateway did not become ready")

def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--seed", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    token = os.environ["KB_TOKEN"]
    wait_for_auth()
    invalid_tokens = ["0" * 64 if token != "0" * 64 else "1" * 64]
    previous = os.environ.get("KB_PREVIOUS_TOKEN")
    if previous is not None:
        assert previous != token, "Rotation test requires a different previous token"
        invalid_tokens.append(previous)
    for invalid in invalid_tokens:
        try:
            Client(invalid).initialize()
        except HTTPError as error:
            if error.code != 401:
                raise
        else:
            raise RuntimeError("Invalid or previous bearer token accepted")
    c = Client(token)
    c.initialize()
    tools = {tool["name"] for tool in c.send("tools/list")["tools"]}
    required = {"kb_start", "kb_observe_repositories", "kb_commit", "kb_search", "kb_read"}
    assert required <= tools
    assert "delete_note" not in tools
    assert c.call("kb_start", {})["schema"] == 2
    if args.seed:
        observed = c.call("kb_observe_repositories", {"repositories": [REPO], "source": TICKET})
        assert observed["new"] == 1
        written = c.call("kb_commit", {"records": [{
            "id": REPO, "kind": "repository", "status": "indexed",
            "summary": "Synthetic ledger refund service", "body": "CI persistence fixture",
            "evidence": ["synthetic@abc:README.md"], "checked_at": "2026-01-01T00:00:00Z",
            "source_revision": "abc", "expected_revision": 1}]})
        assert written["ok"]
    found = c.call("kb_search", {"query": "ledger", "kind": "repository", "max_tokens": 1800})
    assert any(item["id"] == REPO and item["status"] == "indexed" for item in found["items"])
    assert c.call("kb_read", {"record_id": REPO, "revision": 2})["text"] == "CI persistence fixture"
    print("MCP authentication, tool discovery, retrieval and persistence passed.")

if __name__ == "__main__":
    main()
