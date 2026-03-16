from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .costs import estimate_eth_deploy_gas_units, estimate_near_deploy_gas_units, yocto_to_near
from .errors import NEARContractDeployerError
from .rpc import MultiRPC, get_prices_usd
from .signing import build_signed_deploy_tx_base64


def _read_wasm(contract_path: str) -> bytes:
    path = Path(contract_path)
    if not path.exists() or not path.is_file():
        raise NEARContractDeployerError("invalid_contract_path", "contract_path file does not exist", {"contract_path": contract_path})

    data = path.read_bytes()
    if len(data) < 8 or not data.startswith(b"\x00asm"):
        raise NEARContractDeployerError("invalid_wasm", "contract file is not a valid WASM binary", {"contract_path": contract_path})
    return data


class ContractDeployerEngine:
    def __init__(self, rpc: Optional[MultiRPC] = None):
        self.rpc = rpc or MultiRPC()

    def estimate(self, *, contract_path: str, network: str = "mainnet") -> dict[str, Any]:
        wasm = _read_wasm(contract_path)
        size = len(wasm)

        near_gas_price = self.rpc.near_gas_price(network)
        protocol = self.rpc.near_protocol_config(network)
        near_gas_units = estimate_near_deploy_gas_units(contract_size_bytes=size, protocol_config=protocol)
        near_fee_yocto = near_gas_units * near_gas_price
        near_fee_near = yocto_to_near(near_fee_yocto)

        prices = get_prices_usd()
        near_fee_usd = near_fee_near * prices["near"]

        eth_gas_price_wei = self.rpc.eth_gas_price_wei()
        eth_gas_units = estimate_eth_deploy_gas_units(size)
        eth_fee_eth = (eth_gas_units * eth_gas_price_wei) / 1e18
        eth_fee_usd = eth_fee_eth * prices["ethereum"]

        return {
            "network": network,
            "contract_size_bytes": size,
            "near": {
                "estimated_gas_units": near_gas_units,
                "gas_price_yocto": near_gas_price,
                "estimated_fee_near": round(near_fee_near, 6),
                "estimated_fee_usd": round(near_fee_usd, 4),
            },
            "ethereum_equivalent": {
                "estimated_gas_units": eth_gas_units,
                "gas_price_wei": eth_gas_price_wei,
                "estimated_fee_eth": round(eth_fee_eth, 6),
                "estimated_fee_usd": round(eth_fee_usd, 2),
            },
        }

    def deploy(
        self,
        *,
        contract_path: str,
        account_id: str,
        private_key: str,
        network: str = "testnet",
        signer_id: Optional[str] = None,
    ) -> dict[str, Any]:
        signer = signer_id or account_id
        wasm = _read_wasm(contract_path)

        estimate = self.estimate(contract_path=contract_path, network=network)

        # Build signed tx using matching access key for the provided private key.
        _, _, public_key_str = build_signed_deploy_tx_base64(
            signer_id=signer,
            receiver_id=account_id,
            nonce=1,
            block_hash_b58="11111111111111111111111111111111",
            wasm_bytes=wasm,
            private_key=private_key,
        )

        access_key_result = self.rpc.near_access_key(network=network, account_id=signer, public_key=public_key_str)
        nonce = int(access_key_result["result"]["nonce"]) + 1
        block_hash = access_key_result["result"]["block_hash"]

        signed_tx_b64, tx_hash, _ = build_signed_deploy_tx_base64(
            signer_id=signer,
            receiver_id=account_id,
            nonce=nonce,
            block_hash_b58=block_hash,
            wasm_bytes=wasm,
            private_key=private_key,
        )

        result = self.rpc.near_broadcast_tx_commit(network=network, signed_tx_b64=signed_tx_b64)

        explorer_base = "https://nearblocks.io" if network == "mainnet" else "https://testnet.nearblocks.io"
        return {
            "deployed": True,
            "network": network,
            "account_id": account_id,
            "signer_id": signer,
            "tx_hash": tx_hash,
            "explorer_url": f"{explorer_base}/txns/{tx_hash}",
            "near_estimated_fee_usd": estimate["near"]["estimated_fee_usd"],
            "ethereum_equivalent_fee_usd": estimate["ethereum_equivalent"]["estimated_fee_usd"],
            "rpc_result": result.get("result", result),
        }
