from __future__ import annotations


def estimate_near_deploy_gas_units(*, contract_size_bytes: int, protocol_config: dict) -> int:
    tx_costs = protocol_config["result"]["runtime_config"]["transaction_costs"]

    receipt = tx_costs["action_receipt_creation_config"]
    deploy = tx_costs["action_creation_config"]["deploy_contract_cost"]
    deploy_per_byte = tx_costs["action_creation_config"]["deploy_contract_cost_per_byte"]

    total = 0
    total += int(receipt["send_not_sir"]) + int(receipt["execution"])
    total += int(deploy["send_not_sir"]) + int(deploy["execution"])
    total += contract_size_bytes * (int(deploy_per_byte["send_not_sir"]) + int(deploy_per_byte["execution"]))
    return total


def yocto_to_near(value: int) -> float:
    return value / 1e24


def estimate_eth_deploy_gas_units(contract_size_bytes: int) -> int:
    # Rough but practical estimate for EVM contract deploy:
    # base tx + create overhead + bytecode deposit + constructor overhead
    return 53_000 + (contract_size_bytes * 200)
