"""Single-process demo security boundary; requires TLS termination in public mode."""
import time,hmac,hashlib,secrets
from collections import defaultdict,deque
from threading import Lock
from urllib.parse import urlsplit
from starlette.requests import Request
from starlette.responses import JSONResponse

COOKIE="finguard_session"
class Security:
    def __init__(self,settings):
        self.s=settings;self.public=settings.mode=="public"
        if settings.mode not in ("local","public"):raise ValueError("Invalid FINGUARD_MODE")
        origin=urlsplit(settings.public_origin)
        if self.public and (origin.scheme!="https" or not origin.hostname or origin.path or origin.query or origin.fragment or origin.username or len(settings.session_secret)<32 or min(len(settings.analyst_password),len(settings.viewer_password))<12 or settings.analyst_password==settings.viewer_password):
            raise ValueError("Public mode requires HTTPS origin, 32+ character session secret and two distinct 12+ character passwords")
        self.demo_access=self.public and settings.public_demo_access
        if self.demo_access and (settings.planner!="policy" or settings.assistant_llm):raise ValueError("Public guest demo requires local policy-only agents")
        self.host=origin.netloc;self.lock=Lock();self.requests=defaultdict(deque)
    def token(self,role):
        raw=f"{role}.{int(time.time())+8*3600}.{secrets.token_hex(12)}"
        return raw+"."+hmac.new(self.s.session_secret.encode(),raw.encode(),hashlib.sha256).hexdigest()
    def role(self,request):
        if not self.public:return "analyst"
        token=request.cookies.get(COOKIE,"")
        try:
            raw,signature=token.rsplit(".",1);role,expiry,_=raw.split(".")
            expected=hmac.new(self.s.session_secret.encode(),raw.encode(),hashlib.sha256).hexdigest()
            if hmac.compare_digest(signature,expected) and int(expiry)>time.time() and (role in ("analyst","viewer") or (role=="demo" and self.demo_access)):return role
        except (ValueError,TypeError):pass
        return None
    def allowed(self,request):
        path=request.url.path;method=request.method
        if not self.public:return None
        # Minimal platform readiness probes never expose investigation or model data.
        if path=="/healthz" and method in ("GET","HEAD"):return None
        if request.scope["scheme"]!="https" or request.headers.get("host")!=self.host:return (403,"Public mode requires the configured HTTPS origin")
        if method not in ("GET","HEAD","OPTIONS") and request.headers.get("origin")!=self.s.public_origin:return (403,"Origin not allowed")
        if not path.startswith("/api/"):return None
        if path in ("/api/v1/auth/session","/api/v1/auth/login","/api/v1/auth/logout","/api/v1/auth/demo"):return None
        role=self.role(request)
        if not role:return (401,"Sign in required")
        if method not in ("GET","HEAD","OPTIONS"):
            if path in ("/api/v1/transactions","/api/v1/simulator/tick"):return (403,"Synthetic transaction creation is disabled publicly")
            if role=="demo" and method=="POST" and (path in ("/api/v1/investigations","/api/v1/investigations/stream","/api/v1/assistant/query") or (path.startswith("/api/v1/investigations/runs/") and path.endswith("/cancel"))):return None
            if role!="analyst":return (403,"Analyst access required")
        return None
    def rate(self,request):
        if not self.public or (request.url.path=="/healthz" and request.method in ("GET","HEAD")):return True
        now=time.monotonic();path=request.url.path
        bucket="login" if path in ("/api/v1/auth/login","/api/v1/auth/demo") else "run" if request.method=="POST" and path in ("/api/v1/investigations","/api/v1/investigations/stream","/api/v1/assistant/query") and self.role(request)=="demo" else "general"
        key=(request.client.host if request.client else "unknown",bucket)
        limit={"login":8,"run":12,"general":180}[bucket]
        with self.lock:
            if len(self.requests)>4096:
                for k in list(self.requests):
                    if not self.requests[k] or now-self.requests[k][-1]>=60:del self.requests[k]
                if len(self.requests)>4096 and key not in self.requests:return False
            q=self.requests[key]
            while q and now-q[0]>=60:q.popleft()
            if len(q)>=limit:return False
            q.append(now);return True

class Safeguards:
    def __init__(self,app,security):self.app=app;self.security=security
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":return await self.app(scope,receive,send)
        request=Request(scope)
        async def secured_send(message):
            if message["type"]=="http.response.start":
                headers=message.setdefault("headers",[])
                headers.extend([(b"x-content-type-options",b"nosniff"),(b"x-frame-options",b"DENY"),(b"referrer-policy",b"no-referrer")])
                if self.security.public:
                    headers.append((b"strict-transport-security",b"max-age=31536000"))
                    if request.url.path.startswith("/api/"):headers.append((b"cache-control",b"no-store"))
            await send(message)
        async def fail(code,detail):
            await JSONResponse({"detail":detail},status_code=code)(scope,receive,secured_send)
        if not self.security.rate(request):return await fail(429,"Request rate exceeded; retry in one minute")
        denied=self.security.allowed(request)
        if denied:return await fail(*denied)
        if request.method in ("POST","PUT","PATCH"):
            try:
                length=int(request.headers.get("content-length","0"))
            except ValueError:return await fail(400,"Invalid Content-Length")
            if length>16384:return await fail(413,"Request body exceeds 16 KiB")
            body=bytearray()
            while True:
                message=await receive()
                if message["type"]=="http.disconnect":return
                body.extend(message.get("body",b""))
                if len(body)>16384:return await fail(413,"Request body exceeds 16 KiB")
                if not message.get("more_body"):break
            original=receive;sent=False
            async def replay():
                nonlocal sent
                if not sent:sent=True;return {"type":"http.request","body":bytes(body),"more_body":False}
                return await original()
            receive=replay
        await self.app(scope,receive,secured_send)
