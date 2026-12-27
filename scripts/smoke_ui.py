"""HTTP inspection tests against the synthetic CI container."""
import argparse
import json
import os
from urllib.error import HTTPError
from urllib.request import Request,urlopen

BASE=os.environ.get("KB_SMOKE_URL","http://127.0.0.1:8765/mcp").removesuffix("/mcp")
TOKEN=os.environ["KB_UI_TOKEN"]
MCP_TOKEN=os.environ["KB_TOKEN"]

def request(path,data=None,token=None):
    headers={}
    if token is not None: headers["Authorization"]="Bearer "+token
    if data is not None: headers["Content-Type"]="application/json"
    req=Request(BASE+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
    with urlopen(req,timeout=15) as r:
        return r.read(),r.headers

def api(op,data=None):
    body,headers=request("/ui/api/"+op,data or {},TOKEN)
    assert headers["Cache-Control"]=="no-store"
    return json.loads(body)

def rejected(op,data,token,status):
    try:
        request("/ui/api/"+op,data,token)
    except HTTPError as e:
        assert e.code==status,(op,e.code,status)
    else:
        raise AssertionError("Unexpected inspection access: "+op)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--research",action="store_true")
    p.add_argument("--disabled",action="store_true")
    args=p.parse_args()
    health,_=request("/healthz")
    assert health==b"ok"
    if args.disabled:
        try:
            request("/ui",token=TOKEN)
        except HTTPError as e:
            assert e.code in (401,404)
        else:
            raise AssertionError("UI exposed while disabled")
        return
    # The UI credential must not authorize the MCP endpoint.
    try:
        request("/mcp",{},TOKEN)
    except HTTPError as e:
        assert e.code==401
    else:
        raise AssertionError("UI credential accepted by MCP")
    kind="source" if args.research else "repository"
    record="source:ci/paper1" if args.research else "repo:ci/synthetic/ledger"
    html,headers=request("/ui")
    assert b"Context Engine" in html
    assert TOKEN.encode() not in html
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    js,_=request("/ui/app.js")
    assert b"textContent" in js and b"innerHTML" not in js
    request("/ui/style.css")
    for op in ("overview","search","record","field","history","relations","sessions","session","metrics"):
        rejected(op,{"id":record},None,401)
        rejected(op,{"id":record},"incorrect",401)
        rejected(op,{"id":record},MCP_TOKEN,401)
    rejected("commit",{"records":[]},TOKEN,400)
    info=api("overview")
    assert info["pack"]==("research" if args.research else "engineering")
    assert info["schema"]==3
    results=api("search",{"kind":kind})
    assert any(r["id"]==record for r in results["items"])
    assert api("record",{"id":record})["items"][0]["revision"]==2
    assert api("history",{"id":record})["items"][0]["revision"]==2
    assert api("relations",{"id":record})["items"]
    assert "text" in api("field",{"id":record,"revision":2})
    sessions=api("sessions")
    if args.research:
        assert sessions["items"]
        assert api("session",{"id":sessions["items"][0]["id"]})["session"]["finalized"]==1
    report=api("metrics")
    assert report["window_days"]==30
    assert any(r["tool"]=="kb_commit" and r["calls"]>=1 for r in report["tools"])
    assert any(r["tool"]=="kb_start" and r["response_bytes"]>0 for r in report["tools"])
    assert TOKEN not in json.dumps(report)
    if args.research:
        assert any(r["tool"]=="kb_prepare" and r["known_omitted"]>=1 for r in report["tools"])
    print("Inspection API: authentication, read-only data, history, relations and aggregate metrics passed.")

if __name__=="__main__":
    main()
