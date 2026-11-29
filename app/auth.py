"""JWT/OIDC bearer authentication with deny-by-default RBAC."""
import os
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import jwt, JWTError
security=HTTPBearer(auto_error=False)
def current_principal(credentials:HTTPAuthorizationCredentials|None=Depends(security)):
    if credentials is None: raise HTTPException(status_code=401,detail="Bearer token required")
    secret=os.getenv("AUTH_JWT_SECRET")
    if not secret: raise HTTPException(status_code=503,detail="Authentication is not configured")
    try:
        claims=jwt.decode(credentials.credentials,secret,algorithms=[os.getenv("AUTH_JWT_ALGORITHM","HS256")],
                          audience=os.getenv("AUTH_JWT_AUDIENCE","forecasting-api"),
                          issuer=os.getenv("AUTH_JWT_ISSUER","forecasting-identity"))
    except JWTError: raise HTTPException(status_code=401,detail="Invalid or expired access token")
    return {"sub":claims.get("sub"),"roles":claims.get("roles",[]),"tenant":claims.get("tenant")}
def require_roles(*roles):
    def check(principal=Depends(current_principal)):
        if not set(roles).intersection(set(principal["roles"])):
            raise HTTPException(status_code=403,detail="Insufficient role")
        return principal
    return check
