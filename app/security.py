"""JWT/OIDC authentication and role-based access control.
Configure OIDC_ISSUER, OIDC_AUDIENCE and OIDC_JWKS_URL. No permissive production default.
SIMPLE_AUTH=true enables a minimal signed-cookie sign-in page for public demos.
"""
import hmac, os, time
from dataclasses import dataclass
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
import jwt
from jwt import PyJWKClient

SESSION_COOKIE="showcase_session"
bearer=HTTPBearer(auto_error=False)
_jwks=None
@dataclass
class User:
    subject:str
    roles:set[str]
    claims:dict

def simple_auth_enabled():
    return (os.getenv("SIMPLE_AUTH","false").lower() in ("true","1","yes")
            and os.getenv("AUTH_DISABLED","false").lower()!="true")

def _session_secret():
    return os.getenv("SESSION_SECRET") or "dev-showcase-session-secret"

def verify_simple_credentials(username,password):
    expected_user=os.getenv("SIMPLE_AUTH_USERNAME","test")
    expected_password=os.getenv("SIMPLE_AUTH_PASSWORD","test")
    return hmac.compare_digest(username,expected_user) and hmac.compare_digest(password,expected_password)

def create_session_token(username):
    now=int(time.time())
    return jwt.encode({"sub":username,"auth":"simple","iat":now,"exp":now+7*86400},_session_secret(),algorithm="HS256")

def session_user(request:Request):
    if not simple_auth_enabled(): return None
    token=request.cookies.get(SESSION_COOKIE)
    if not token: return None
    try:
        claims=jwt.decode(token,_session_secret(),algorithms=["HS256"])
    except Exception:
        return None
    if claims.get("auth")!="simple": return None
    return User(str(claims.get("sub","")),{"viewer","operator","reviewer"},claims)

def current_user(request:Request,credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
    if os.getenv("AUTH_DISABLED","false").lower()=="true" and os.getenv("ENVIRONMENT","development") in ("development","test"):
        return User("local-dev",{"admin","operator","reviewer","viewer"},{"sub":"local-dev"})
    session=session_user(request)
    if session: return session
    token=(credentials.credentials if credentials else request.cookies.get("access_token"))
    if not token: raise HTTPException(401,"Sign in through your organization's OIDC provider.")
    issuer=os.getenv("OIDC_ISSUER"); audience=os.getenv("OIDC_AUDIENCE"); jwks_url=os.getenv("OIDC_JWKS_URL")
    if not all((issuer,audience,jwks_url)): raise HTTPException(503,"OIDC is not configured.")
    global _jwks
    try:
        if _jwks is None: _jwks=PyJWKClient(jwks_url)
        key=_jwks.get_signing_key_from_jwt(token).key
        claims=jwt.decode(token,key,algorithms=["RS256","ES256"],audience=audience,issuer=issuer)
    except Exception: raise HTTPException(401,"Invalid or expired access token.")
    raw=claims.get("roles",claims.get("groups",[]))
    if isinstance(raw,str): raw=[raw]
    return User(str(claims.get("sub","")),set(raw),claims)

def require_roles(*allowed):
    def dependency(user:User=Depends(current_user)):
        if not user.roles.intersection(allowed) and "admin" not in user.roles:
            raise HTTPException(403,"Your role is not permitted to perform this action.")
        return user
    return dependency
