"""Reversible authenticated encryption for email stored in the database."""

import base64
import binascii
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSION = b"\x01"
AAD = b"dma-auth-email-v1"


def _key():
    encoded = os.getenv("AUTH_EMAIL_KEY", "").strip()
    try:
        key = base64.urlsafe_b64decode(encoded)
    except (ValueError, binascii.Error):
        key = b""
    if len(key) != 32:
        raise RuntimeError("AUTH_EMAIL_KEY에 32바이트 AES 키의 URL-safe Base64 값을 설정해 주세요")
    return key


def configured():
    try:
        _key()
        return True
    except RuntimeError:
        return False


def encrypt(email):
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_key()).encrypt(nonce, email.encode("utf-8"), AAD)
    return VERSION + nonce + ciphertext


def decrypt(value):
    raw = bytes(value)
    if not raw.startswith(VERSION) or len(raw) < 30:
        raise ValueError("저장된 이메일 형식이 올바르지 않습니다")
    return AESGCM(_key()).decrypt(raw[1:13], raw[13:], AAD).decode("utf-8")


def encrypt_share_token(token):
    nonce = secrets.token_bytes(12)
    return VERSION + nonce + AESGCM(_key()).encrypt(nonce, token.encode("utf-8"), b"dma-share-token-v1")


def decrypt_share_token(value):
    raw = bytes(value)
    if not raw.startswith(VERSION) or len(raw) < 30:
        raise ValueError("저장된 공유 링크 형식이 올바르지 않습니다")
    return AESGCM(_key()).decrypt(raw[1:13], raw[13:], b"dma-share-token-v1").decode("utf-8")


