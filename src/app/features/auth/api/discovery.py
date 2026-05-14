from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.settings import Settings, get_settings

router = APIRouter()


@router.get("/.well-known/openid-configuration")
def discovery(settings: Settings = Depends(get_settings)) -> JSONResponse:
    issuer = str(settings.issuer_url)
    base = issuer if issuer.endswith("/") else issuer + "/"
    doc = {
        "issuer": issuer,
        "token_endpoint": f"{base}connect/token",
        "jwks_uri": f"{base}.well-known/jwks",
        "grant_types_supported": [
            "client_credentials",
            "password",
            "refresh_token",
            "ticket_exchange",
        ],
        "scopes_supported": list(settings.oauth_scopes_supported),
        "claims_supported": ["aud", "exp", "iat", "iss", "sub", "tenant_id"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "subject_types_supported": ["public"],
        "prompt_values_supported": ["consent", "login", "none", "select_account"],
        "token_endpoint_auth_methods_supported": [
            "client_secret_post",
            "private_key_jwt",
            "client_secret_basic",
        ],
        "require_pushed_authorization_requests": False,
        "claims_parameter_supported": False,
        "request_parameter_supported": False,
        "request_uri_parameter_supported": False,
        "tls_client_certificate_bound_access_tokens": False,
        "authorization_response_iss_parameter_supported": True,
    }
    return JSONResponse(doc)
