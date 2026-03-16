from near_langchain_contract_deployer.costs import estimate_eth_deploy_gas_units, estimate_near_deploy_gas_units


def test_near_gas_estimation_from_protocol_config() -> None:
    protocol = {
        "result": {
            "runtime_config": {
                "transaction_costs": {
                    "action_receipt_creation_config": {"send_not_sir": 10, "execution": 20},
                    "action_creation_config": {
                        "deploy_contract_cost": {"send_not_sir": 30, "execution": 40},
                        "deploy_contract_cost_per_byte": {"send_not_sir": 2, "execution": 3},
                    },
                }
            }
        }
    }
    gas = estimate_near_deploy_gas_units(contract_size_bytes=100, protocol_config=protocol)
    assert gas == (10 + 20 + 30 + 40 + 100 * (2 + 3))


def test_eth_deploy_gas_estimation_scales_with_size() -> None:
    small = estimate_eth_deploy_gas_units(1_000)
    large = estimate_eth_deploy_gas_units(10_000)
    assert large > small
