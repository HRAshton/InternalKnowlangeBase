"""Read-only inspection API; the public shell contains no knowledge or credentials."""
import json
from pathlib import Path
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.routing import Route
from starlette.concurrency import run_in_threadpool
from .policy import authorized
from .inspection import overview, history, relations
from .metrics import Metrics

ASSETS=Path(__file__).resolve().parent/"ui"
SECURITY={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
          "Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
          "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}
MAX_REQUEST=16384

def create_ui(store_provider,token):
    async def shell(request):
        return FileResponse(ASSETS/"index.html",media_type="text/html",headers=SECURITY)
    async def script(request):
        return FileResponse(ASSETS/"app.js",media_type="application/javascript",headers=SECURITY)
    async def style(request):
        return FileResponse(ASSETS/"style.css",media_type="text/css",headers=SECURITY)

    def dispatch(operation, data):
        store=store_provider()
        if operation=="overview": return overview(store)
        if operation=="metrics": return Metrics(store).report()
        if operation=="search":
            return store.search(query=data.get("query",""),kind=data.get("kind",""),
                status=data.get("status",""),offset=data.get("offset",0),limit=20,max_tokens=12000)
        if operation=="record":
            return store.expand([data["id"]],max_tokens=16000)
        if operation=="field":
            return store.read(data["id"],offset=data.get("offset",0),max_tokens=12000,
                revision=data.get("revision",0),field=data.get("field","body"))
        if operation=="history": return history(store,data["id"],data.get("offset",0))
        if operation=="relations": return relations(store,data["id"],data.get("offset",0))
        if operation=="sessions":
            return store.sessions(mode=data.get("mode",""),offset=data.get("offset",0),max_tokens=12000)
        if operation=="session":
            return store.resume(data["id"],max_tokens=16000,offset=data.get("offset",0))
        raise ValueError("Unknown operation")

    async def api(request: Request):
        if not authorized(request.scope.get("headers",[]),token):
            return JSONResponse({"error":"Unauthorized"},401,headers=SECURITY)
        if request.headers.get("content-type","").split(";")[0].lower()!="application/json":
            return JSONResponse({"error":"JSON required"},415,headers=SECURITY)
        # No cookies, no permissive CORS, no token in URL. POST here is read-only,
        # keeping identifiers/search text out of query strings and proxy URLs.
        try:
            chunks=bytearray()
            async for chunk in request.stream():
                chunks.extend(chunk)
                if len(chunks)>MAX_REQUEST:
                    return JSONResponse({"error":"Request too large"},413,headers=SECURITY)
            data=json.loads(chunks)
            if not isinstance(data,dict): raise ValueError()
            result=await run_in_threadpool(dispatch,request.path_params["operation"],data)
            return JSONResponse(result,headers=SECURITY)
        except (ValueError,TypeError,KeyError,OverflowError):
            return JSONResponse({"error":"Invalid inspection request"},400,headers=SECURITY)
        except Exception:
            return JSONResponse({"error":"Inspection unavailable"},503,headers=SECURITY)

    return Starlette(routes=[
        Route("/ui",shell,methods=["GET"]),Route("/ui/",shell,methods=["GET"]),
        Route("/ui/app.js",script,methods=["GET"]),Route("/ui/style.css",style,methods=["GET"]),
        Route("/ui/api/{operation}",api,methods=["POST"]),
    ])

class InspectionRouter:
    """Preserve the MCP application's lifespan; route only the UI HTTP subtree."""
    def __init__(self,mcp_app,ui_app):
        self.mcp_app=mcp_app
        self.ui_app=ui_app
    async def __call__(self,scope,receive,send):
        path=scope.get("path","")
        if scope["type"]=="http" and (path=="/ui" or path.startswith("/ui/")):
            return await self.ui_app(scope,receive,send)
        return await self.mcp_app(scope,receive,send)
