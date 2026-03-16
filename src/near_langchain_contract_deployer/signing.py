from __future__ import annotations

import base64
import hashlib
import struct
from typing import Tuple

import base58
from nacl.signing import SigningKey

from .errors import NEARContractDeployerError


def _encode_u32(value: int) -> bytes:
    return struct.pack("<I", value)


def _encode_u64(value: int) -> bytes:
    return struct.pack("<Q", value)


def _encode_string(value: str) -> bytes:
    raw = value.encode("utf-8")
    return _encode_u32(len(raw)) + raw


def _encode_vec_u8(value: bytes) -> bytes:
    return _encode_u32(len(value)) + value


def _parse_private_key(private_key: str) -> SigningKey:
    if private_key.startswith("ed25519:"):
        private_key = private_key.split(":", 1)[1]

    try:
        raw = base58.b58decode(private_key)
    except Exception as exc:
        raise NEARContractDeployerError("invalid_private_key", "private_key must be valid base58") from exc

    if len(raw) == 32:
        return SigningKey(raw)
    if len(raw) == 64:
        return SigningKey(raw[:32])

    raise NEARContractDeployerError(
        "invalid_private_key",
        "private key must decode to 32-byte seed or 64-byte secret+public key",
        {"decoded_length": len(raw)},
    )


def _public_key_from_signing_key(signing_key: SigningKey) -> bytes:
    return bytes(signing_key.verify_key)


def _encode_public_key(public_key: bytes) -> bytes:
    if len(public_key) != 32:
        raise NEARContractDeployerError("invalid_public_key", "public key must be 32 bytes")
    return b"\x00" + public_key  # key type = 0 (ed25519)


def _encode_deploy_action(wasm_bytes: bytes) -> bytes:
    # Action enum variant index for DeployContract = 1
    return b"\x01" + _encode_vec_u8(wasm_bytes)


def build_signed_deploy_tx_base64(
    *,
    signer_id: str,
    receiver_id: str,
    nonce: int,
    block_hash_b58: str,
    wasm_bytes: bytes,
    private_key: str,
) -> Tuple[str, str, str]:
    signing_key = _parse_private_key(private_key)
    public_key = _public_key_from_signing_key(signing_key)

    try:
        block_hash = base58.b58decode(block_hash_b58)
    except Exception as exc:
        raise NEARContractDeployerError("invalid_block_hash", "block_hash is not valid base58") from exc

    if len(block_hash) != 32:
        raise NEARContractDeployerError("invalid_block_hash", "block_hash must decode to 32 bytes")

    tx = bytearray()
    tx += _encode_string(signer_id)
    tx += _encode_public_key(public_key)
    tx += _encode_u64(nonce)
    tx += _encode_string(receiver_id)
    tx += block_hash
    tx += _encode_u32(1)
    tx += _encode_deploy_action(wasm_bytes)

    tx_hash = hashlib.sha256(bytes(tx)).digest()
    signature = signing_key.sign(tx_hash).signature

    signed_tx = bytes(tx) + b"\x00" + signature  # Signature enum: key_type=0 + 64 bytes
    signed_tx_b64 = base64.b64encode(signed_tx).decode("ascii")

    return (
        signed_tx_b64,
        base58.b58encode(tx_hash).decode("ascii"),
        "ed25519:" + base58.b58encode(public_key).decode("ascii"),
    )
