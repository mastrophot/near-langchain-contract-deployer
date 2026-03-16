from __future__ import annotations

import itertools
import time
from typing import Any

import httpx

from .errors import NEARContractDeployerError

RPC_BY_NETWORK = {
    "mainnet": ["https://rpc.mainnet.near.org", "https://free.rpc.fastnear.com"],
    "testnet": ["https://rpc.testnet.near.org", "https://test.rpc.fastnear.com"],
}

ETH_RPC = [
    "https://ethereum-rpc.publicnode.com",
    "https://eth.llamarpc.com",
    "https://1rpc.io/eth",
]


class MultiRPC:
    def __init__(self, timeout_seconds: float = 20.0, max_retries: int = 3, backoff_seconds: float = 0.5):
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

    def _rpc_near(self, network: str, method: str, params: Any) -> dict[str, Any]:
        urls = RPC_BY_NETWORK.get(network)
        if not urls:
            raise NEARContractDeployerError("invalid_network", "network must be mainnet or testnet", {"network": network})

        payload = {"jsonrpc": "2.0", "id": "near-contract-deployer", "method": method, "params": params}
        return self._rpc_with_fallback(urls, payload)

    def _rpc_eth(self, method: str, params: Any) -> dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return self._rpc_with_fallback(ETH_RPC, payload)

    def _rpc_with_fallback(self, urls: list[str], payload: dict[str, Any]) -> dict[str, Any]:
        attempts = max(1, self.max_retries)
        cycle = itertools.cycle(urls)
        errors: list[str] = []

        for i in range(attempts):
            url = next(cycle)
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    response = client.post(url, json=payload)
                    response.raise_for_status()
                    data = response.json()
            except httpx.HTTPError as exc:
                errors.append(f"{url}: {exc}")
                if i < attempts - 1:
                    time.sleep(self.backoff_seconds * (i + 1))
                continue

            if "error" in data:
                errors.append(f"{url}: {data['error']}")
                if i < attempts - 1:
                    time.sleep(self.backoff_seconds * (i + 1))
                continue
            return data

        raise NEARContractDeployerError("rpc_error", "all RPC endpoints failed", {"errors": errors})

    def near_gas_price(self, network: str) -> int:
        return int(self._rpc_near(network, "gas_price", [None])["result"]["gas_price"])

    def near_protocol_config(self, network: str) -> dict[str, Any]:
        return self._rpc_near(network, "EXPERIMENTAL_protocol_config", {"finality": "final"})

    def near_access_key(self, network: str, account_id: str, public_key: str) -> dict[str, Any]:
        params = {
            "request_type": "view_access_key",
            "finality": "final",
            "account_id": account_id,
            "public_key": public_key,
        }
        return self._rpc_near(network, "query", params)

    def near_broadcast_tx_commit(self, network: str, signed_tx_b64: str) -> dict[str, Any]:
        return self._rpc_near(network, "broadcast_tx_commit", [signed_tx_b64])

    def near_latest_block(self, network: str) -> dict[str, Any]:
        return self._rpc_near(network, "block", {"finality": "final"})

    def eth_gas_price_wei(self) -> int:
        raw = self._rpc_eth("eth_gasPrice", [])["result"]
        return int(raw, 16)


def get_prices_usd(timeout_seconds: float = 10.0) -> dict[str, float]:
    url = "https://api.coingecko.com/api/v3/simple/price?ids=near,ethereum&vs_currencies=usd"
    with httpx.Client(timeout=timeout_seconds) as client:
        response = client.get(url)
        response.raise_for_status()
        data = response.json()
    return {
        "near": float(data["near"]["usd"]),
        "ethereum": float(data["ethereum"]["usd"]),
    }
