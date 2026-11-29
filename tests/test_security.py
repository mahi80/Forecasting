from starlette.requests import Request
from fastapi import HTTPException
from app.security import current_user

def request():
    return Request({"type":"http","method":"GET","path":"/","headers":[],"query_string":b"","server":("test",80),"client":("127.0.0.1",1),"scheme":"http"})

def test_auth_bypass_only_works_in_development(monkeypatch):
    monkeypatch.setenv("AUTH_DISABLED","true")
    monkeypatch.setenv("ENVIRONMENT","development")
    assert "admin" in current_user(request(),None).roles

def test_auth_bypass_is_rejected_in_production(monkeypatch):
    monkeypatch.setenv("AUTH_DISABLED","true")
    monkeypatch.setenv("ENVIRONMENT","production")
    monkeypatch.delenv("OIDC_ISSUER",raising=False)
    with pytest.raises(HTTPException) as exc:
        current_user(request(),None)
    assert exc.value.status_code==401

import pytest
