import json

from near_langchain_contract_deployer.tool import NEARContractDeployer


class FakeEngine:
    def estimate(self, *, contract_path: str, network: str):
        return {
            "near": {"estimated_fee_usd": 0.02},
            "ethereum_equivalent": {"estimated_fee_usd": 50.0},
        }

    def deploy(self, **kwargs):
        return {
            "near_estimated_fee_usd": 0.02,
            "ethereum_equivalent_fee_usd": 50.0,
            "tx_hash": "fakehash",
        }


def test_tool_dry_run_message() -> None:
    tool = NEARContractDeployer(engine=FakeEngine())
    out = tool.invoke(
        {
            "contract_path": "./contract.wasm",
            "account_id": "test.testnet",
            "network": "testnet",
            "dry_run": True,
        }
    )
    assert "Estimated deploy cost on NEAR" in out
    assert "Ethereum equivalent" in out


def test_tool_live_run_message() -> None:
    tool = NEARContractDeployer(engine=FakeEngine())
    out = tool.invoke(
        {
            "contract_path": "./contract.wasm",
            "account_id": "test.testnet",
            "network": "testnet",
            "dry_run": False,
            "private_key": "ed25519:dummy",
        }
    )
    assert "Deployed for" in out
    assert "Tx:" in out


def test_tool_missing_account_id_returns_structured_error() -> None:
    tool = NEARContractDeployer(engine=FakeEngine())
    out = tool.invoke(
        {
            "contract_path": "./contract.wasm",
            "dry_run": True,
        }
    )
    data = json.loads(out)
    assert data["error"] == "missing_account_id"
