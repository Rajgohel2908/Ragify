"""
backend/scripts/make_test_user_token.py — Generate test JWT tokens for Ragify end-user testing.
Supports generating valid, expired, wrong-aud, wrong-iss, and tampered tokens.
"""
import argparse
import json
import time
from datetime import datetime, timedelta, timezone
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
import jwt


def generate_rsa_keypair():
    """Generate a test RSA private/public keypair in PEM format."""
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    return priv_pem, pub_pem


def create_token(
    sub: str,
    key: str,
    algorithm: str = "RS256",
    issuer: str = "https://client.example.com",
    audience: str = "locus-assistant",
    expires_in_seconds: int = 3600,
    nbf_offset_seconds: int = 0,
    claims: dict = None,
    tamper: bool = False,
) -> str:
    now = int(time.time())
    payload = {
        "sub": str(sub),
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + expires_in_seconds,
    }
    if nbf_offset_seconds != 0:
        payload["nbf"] = now + nbf_offset_seconds
    if claims:
        payload.update(claims)

    token = jwt.encode(payload, key, algorithm=algorithm)
    if isinstance(token, bytes):
        token = token.decode("utf-8")

    if tamper:
        # Modify characters in the signature to guarantee invalid signature
        parts = token.split(".")
        if len(parts) == 3:
            sig = parts[2]
            flip = "X" if sig[5] != "X" else "Y"
            tampered_sig = sig[:5] + flip + sig[6:]
            token = f"{parts[0]}.{parts[1]}.{tampered_sig}"

    return token


def main():
    parser = argparse.ArgumentParser(description="Generate test end-user JWT for Ragify")
    parser.add_argument("--sub", default="user_123", help="Subject user ID")
    parser.add_argument("--alg", default="RS256", choices=["RS256", "HS256"], help="Algorithm")
    parser.add_argument("--secret", default="dev-secret-key-12345678901234567890", help="Secret for HS256")
    parser.add_argument("--expired", action="store_true", help="Generate an already expired token")
    parser.add_argument("--tamper", action="store_true", help="Tamper with signature")
    parser.add_argument("--keypair", action="store_true", help="Generate a fresh RSA keypair and print public/private PEM")
    args = parser.parse_args()

    if args.keypair:
        priv, pub = generate_rsa_keypair()
        print("=== PRIVATE KEY ===")
        print(priv)
        print("=== PUBLIC KEY ===")
        print(pub)
        return

    exp = -3600 if args.expired else 3600
    if args.alg == "RS256":
        priv, pub = generate_rsa_keypair()
        tok = create_token(args.sub, priv, algorithm="RS256", expires_in_seconds=exp, tamper=args.tamper)
        print(f"Token ({args.alg}): {tok}")
        print("\nConfig public_key for Assistant:")
        print(pub)
    else:
        tok = create_token(args.sub, args.secret, algorithm="HS256", expires_in_seconds=exp, tamper=args.tamper)
        print(f"Token ({args.alg}): {tok}")


if __name__ == "__main__":
    main()
