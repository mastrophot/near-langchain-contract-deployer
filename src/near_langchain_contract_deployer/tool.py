from __future__ import annotations

import json
import os
import re
from typing import Any, Optional, Type

from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from .deployer import ContractDeployerEngine
from .errors import NEARContractDeployerError

NEAR_ACCOUNT_RE = re.compile(r"^(?:[a-f0-9]{64}|(?:[a-z0-9]+[-_])*[a-z0-9]+(?:\.(?:[a-z0-9]+[-_])*[a-z0-9]+)*)$")


class DeployInput(BaseModel):
    contract_path: str = Field(description="Path to compiled WASM contract")
    account_id: Optional[str] = Field(default=None, description="NEAR account to deploy to")
    network: str = Field(default="testnet", description="mainnet or testnet")
    dry_run: bool = Field(default=True, description="If true, only estimate and do not send transaction")
    private_key: Optional[str] = Field(
        default=None,
        description="Optional ed25519 private key (prefer setting NEAR_PRIVATE_KEY env var instead of passing in prompt)",
    )
    signer_id: Optional[str] = Field(default=None, description="Optional signer account, defaults to account_id")


class NEARContractDeployer(BaseTool):
    name: str = "near_contract_deployer"
    description: str = (
        "Deploy smart contracts to NEAR Protocol - the lowest-cost blockchain for contract deployment. "
        "Typical cost: $0.01-0.10"
    )
    args_schema: Type[BaseModel] = DeployInput
    engine: Any = Field(default_factory=ContractDeployerEngine)

    def _run(
        self,
        contract_path: str,
        account_id: Optional[str] = None,
        network: str = "testnet",
        dry_run: bool = True,
        private_key: Optional[str] = None,
        signer_id: Optional[str] = None,
    ) -> str:
        try:
            if not account_id:
                raise NEARContractDeployerError(
                    "missing_account_id",
                    "account_id is required",
                    {"hint": "pass account_id for estimate/deploy"},
                )
            if len(account_id) < 2 or len(account_id) > 64 or not NEAR_ACCOUNT_RE.match(account_id):
                raise NEARContractDeployerError(
                    "invalid_account_id",
                    "account_id must be a valid NEAR account identifier",
                    {"account_id": account_id},
                )
            if network not in {"mainnet", "testnet"}:
                raise NEARContractDeployerError(
                    "invalid_network",
                    "network must be mainnet or testnet",
                    {"network": network},
                )

            estimate = self.engine.estimate(contract_path=contract_path, network=network)
            near_usd = estimate["near"]["estimated_fee_usd"]
            eth_usd = estimate["ethereum_equivalent"]["estimated_fee_usd"]

            resolved_key = private_key or os.environ.get("NEAR_PRIVATE_KEY")
            if dry_run or not resolved_key:
                return (
                    f"Estimated deploy cost on NEAR: ${near_usd:.4f} "
                    f"(Ethereum equivalent: ${eth_usd:.2f}). "
                    "Dry-run completed; set NEAR_PRIVATE_KEY (or private_key) and pass dry_run=false for live deployment."
                )

            deployed = self.engine.deploy(
                contract_path=contract_path,
                account_id=account_id,
                private_key=resolved_key,
                network=network,
                signer_id=signer_id,
            )
            return (
                f"Deployed for ${deployed['near_estimated_fee_usd']:.4f} "
                f"(Ethereum: ${deployed['ethereum_equivalent_fee_usd']:.2f}). "
                f"Tx: {deployed['tx_hash']}"
            )
        except NEARContractDeployerError as exc:
            return json.dumps(exc.to_dict(), ensure_ascii=False)
        except Exception as exc:  # pragma: no cover
            return json.dumps({"error": "internal_error", "message": str(exc)}, ensure_ascii=False)
