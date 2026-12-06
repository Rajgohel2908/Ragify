"""
backend/access/tokens.py — End-user token verification.
Stage C of Ragify Connections.

Supports RS256, ES256, EdDSA (and HS256 strictly in dev/test with ALLOW_INSECURE_DEV_TOKENS=1).
Validates exp, nbf, iss, aud. Fails closed with TokenValidationError.
"""
import os
import time
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from pydantic import BaseModel, Field
import jwt
from jwt.exceptions import (
    ExpiredSignatureError,
    ImmatureSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    DecodeError,
    PyJWTError,
)


class TokenValidationError(Exception):
    """Raised when an end-user token is invalid, expired, or malformed."""
    def __init__(self, message: str, code: str = "invalid_token"):
        super().__init__(message)
        self.message = message
        self.code = code


class UserTokenConfig(BaseModel):
    """Configuration for end-user token validation on an Assistant."""
    issuer: Optional[str] = None
    audience: Optional[str] = None
    algorithms: List[str] = Field(default_factory=lambda: ["RS256", "ES256", "EdDSA"])
    public_key: Optional[str] = None       # PEM encoded public key or secret for HS256
    jwks_url: Optional[str] = None         # Remote JWKS endpoint
    user_id_claim: str = "sub"             # Claim representing the user ID (e.g. sub, uid, customer_id)
    claims_map: Optional[Dict[str, str]] = None  # Mapping of client claims to Ragify claims


@dataclass
class UserTokenClaims:
    sub: str
    claims: Dict[str, Any]
    raw_token: str


def verify_user_token(token: str, config_dict: Optional[Dict[str, Any]]) -> UserTokenClaims:
    """
    Verify and decode an end-user JWT token against the assistant's user_token_config.
    Fails closed on any error. Never falls back to anonymous.
    """
    if not token or not token.strip():
        raise TokenValidationError("Token string is empty or missing", code="empty_token")

    if not config_dict:
        raise TokenValidationError(
            "Assistant is not configured to verify end-user tokens (user_token_config is empty)",
            code="not_configured"
        )

    try:
        config = UserTokenConfig(**config_dict)
    except Exception as e:
        raise TokenValidationError(f"Invalid user token configuration: {str(e)}", code="invalid_config")

    # Inspect unverified header for algorithm check
    try:
        unverified_headers = jwt.get_unverified_header(token)
    except Exception as e:
        raise TokenValidationError(f"Malformed token header: {str(e)}", code="malformed_header")

    alg = unverified_headers.get("alg")
    if not alg:
        raise TokenValidationError("Token header is missing 'alg'", code="missing_algorithm")

    # Check allowed algorithms
    allowed_algs = [a.upper() for a in config.algorithms]
    if alg.upper() not in allowed_algs:
        raise TokenValidationError(
            f"Algorithm '{alg}' is not in allowed algorithms: {allowed_algs}",
            code="algorithm_not_allowed"
        )

    # Insecure HS256 guard
    if alg.upper().startswith("HS"):
        import config as app_config
        allow_insecure = (
            os.getenv("ALLOW_INSECURE_DEV_TOKENS", "0") == "1"
            or (not app_config.IS_PRODUCTION and os.getenv("APP_ENV", "dev").lower() in ("dev", "test"))
        )
        if not allow_insecure:
            raise TokenValidationError(
                "Symmetric HMAC (HS256) algorithms are forbidden in production. "
                "Use asymmetric signatures (RS256, ES256, EdDSA) or set ALLOW_INSECURE_DEV_TOKENS=1 in dev/test.",
                code="insecure_algorithm"
            )

    # Key resolution
    key = config.public_key
    if not key:
        # If jwks_url is configured, fetch JWKS with SSRF protection + httpx
        if config.jwks_url:
            try:
                import config as app_config
                from crawler.ssrf_guard import validate_url
                import httpx
                if app_config.IS_PRODUCTION and not config.jwks_url.lower().startswith("https://"):
                    raise TokenValidationError("JWKS URL must use https:// in production.", code="insecure_jwks_url")
                validate_url(config.jwks_url)
                with httpx.Client(timeout=5.0, follow_redirects=False) as client:
                    resp = client.get(config.jwks_url, headers={"User-Agent": "Ragify-Auth/1.0"})
                    resp.raise_for_status()
                    jwks_data = resp.json()
                from jwt import PyJWKSet
                jwk_set = PyJWKSet.from_dict(jwks_data)
                kid = unverified_headers.get("kid")
                key_match = None
                for jwk in jwk_set.keys:
                    if kid is None or jwk.key_id == kid:
                        key_match = jwk.key
                        break
                if not key_match:
                    raise TokenValidationError(f"No matching key found in JWKS for kid '{kid}'", code="key_not_found")
                key = key_match
            except TokenValidationError:
                raise
            except Exception as e:
                raise TokenValidationError(f"Failed to fetch or parse JWKS from {config.jwks_url}: {str(e)}", code="jwks_error")
        else:
            raise TokenValidationError("Neither public_key nor jwks_url is configured", code="no_key_configured")

    # Decode options
    decode_options = {
        "verify_signature": True,
        "verify_exp": True,
        "verify_nbf": True,
        "verify_iat": True,
        "require": ["exp"],
    }
    decode_kwargs: Dict[str, Any] = {
        "algorithms": [alg],
        "options": decode_options,
    }

    if config.issuer:
        decode_kwargs["issuer"] = config.issuer
        decode_options["verify_iss"] = True
    else:
        decode_options["verify_iss"] = False

    if config.audience:
        decode_kwargs["audience"] = config.audience
        decode_options["verify_aud"] = True
    else:
        decode_options["verify_aud"] = False

    # Perform verification
    try:
        payload = jwt.decode(token, key, **decode_kwargs)
    except ExpiredSignatureError:
        raise TokenValidationError("End-user token has expired", code="token_expired")
    except ImmatureSignatureError:
        raise TokenValidationError("End-user token is not yet valid (nbf)", code="token_immature")
    except InvalidAudienceError:
        raise TokenValidationError(f"End-user token audience does not match expected '{config.audience}'", code="invalid_audience")
    except InvalidIssuerError:
        raise TokenValidationError(f"End-user token issuer does not match expected '{config.issuer}'", code="invalid_issuer")
    except InvalidSignatureError:
        raise TokenValidationError("End-user token signature is invalid or forged", code="invalid_signature")
    except DecodeError as e:
        raise TokenValidationError(f"End-user token decoding failed: {str(e)}", code="decode_error")
    except PyJWTError as e:
        raise TokenValidationError(f"End-user token validation failed: {str(e)}", code="validation_error")

    # Extract user ID
    user_id_claim = config.user_id_claim or "sub"
    user_id = payload.get(user_id_claim)
    if user_id is None or str(user_id).strip() == "":
        raise TokenValidationError(
            f"User ID claim '{user_id_claim}' is missing or empty in token payload",
            code="missing_user_id"
        )

    # Optional claims mapping
    mapped_claims = dict(payload)
    if config.claims_map:
        for client_k, locus_k in config.claims_map.items():
            if client_k in payload:
                mapped_claims[locus_k] = payload[client_k]

    return UserTokenClaims(sub=str(user_id), claims=mapped_claims, raw_token=token)
