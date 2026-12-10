import json

import pytest

from er_aws_rds.input import AppInterfaceInput, TerraformModuleData

from .conftest import DEFAULT_PARAMETER_GROUP, input_data, input_object

EXPECTED_DEFAULT_PARAMETER_GROUP = DEFAULT_PARAMETER_GROUP | {
    "name": "test-rds-test-pg",
}
BLUE_GREEN_DEPLOYMENT_PARAMETER_GROUP = {
    "name": "postgres-16",
    "family": "postgres16",
    "description": "Parameter Group for PostgreSQL 16",
    "parameters": [],
}
EXPECTED_BLUE_GREEN_DEPLOYMENT_PARAMETER_GROUP = (
    BLUE_GREEN_DEPLOYMENT_PARAMETER_GROUP
    | {
        "name": "test-rds-postgres-16",
    }
)


def test_parameter_group_names() -> None:
    """Ensure terraform model gets the right parameter group names"""
    model = input_object()
    tf_model = TerraformModuleData(ai_input=model).model_dump()

    assert tf_model["parameter_groups"] == [EXPECTED_DEFAULT_PARAMETER_GROUP]


@pytest.mark.parametrize("enabled", [True, False])
def test_parameter_groups_with_blue_green_deployment(*, enabled: bool) -> None:
    """Test parameter groups with blue-green deployment"""
    model = input_object({
        "data": {
            "blue_green_deployment": {
                "enabled": enabled,
                "switchover": False,
                "delete": False,
                "target": {
                    "parameter_group": BLUE_GREEN_DEPLOYMENT_PARAMETER_GROUP,
                },
            },
        }
    })
    tf_model = TerraformModuleData(ai_input=model).model_dump()

    assert tf_model["parameter_groups"] == [
        EXPECTED_DEFAULT_PARAMETER_GROUP,
        EXPECTED_BLUE_GREEN_DEPLOYMENT_PARAMETER_GROUP,
    ]


def test_parameter_groups_when_blue_green_deployment_has_duplicate() -> None:
    """Test parameter groups when blue-green deployment has duplicate"""
    model = input_object({
        "data": {
            "parameter_group": DEFAULT_PARAMETER_GROUP,
            "blue_green_deployment": {
                "enabled": False,
                "switchover": False,
                "delete": False,
                "target": {
                    "parameter_group": DEFAULT_PARAMETER_GROUP,
                },
            },
        }
    })
    tf_model = TerraformModuleData(ai_input=model).model_dump()

    assert tf_model["parameter_groups"] == [EXPECTED_DEFAULT_PARAMETER_GROUP]


@pytest.mark.parametrize(
    "source_config",
    [
        pytest.param(
            {"replicate_source_db": "test-rds-source"},
            id="direct-replica",
        ),
        pytest.param(
            {
                "replica_source": {
                    "identifier": "test-rds-source",
                    "region": "us-east-1",
                },
                "db_subnet_group_name": None,
            },
            id="same-region-replica",
        ),
        pytest.param(
            {
                "replica_source": {
                    "identifier": "test-rds-source",
                    "region": "us-west-2",
                },
                "db_subnet_group_name": "custom-subnet-group",
            },
            id="cross-region-replica",
        ),
        pytest.param(
            {
                "snapshot_identifier": "test-snapshot",
                "output_resource_db_name": "restored_database",
            },
            id="snapshot-restore",
        ),
    ],
)
def test_allocated_storage_is_serialized_for_replica_and_snapshot(
    source_config: dict,
) -> None:
    """Serialize configured storage for replicas and snapshot restores."""
    model = input_object({"data": source_config})
    tf_model = TerraformModuleData(ai_input=model).model_dump(exclude_none=True)

    assert tf_model["rds_instance"]["allocated_storage"] == 20


@pytest.mark.parametrize(
    "source_config",
    [
        pytest.param(
            {
                "replicate_source_db": "test-rds-source",
                "allocated_storage": None,
            },
            id="replica-null",
        ),
        pytest.param(
            {"replicate_source_db": "test-rds-source"},
            id="replica",
        ),
        pytest.param(
            {
                "snapshot_identifier": "test-snapshot",
                "output_resource_db_name": "restored_database",
                "allocated_storage": None,
            },
            id="snapshot-null",
        ),
        pytest.param(
            {
                "snapshot_identifier": "test-snapshot",
                "output_resource_db_name": "restored_database",
            },
            id="snapshot",
        ),
    ],
)
def test_unset_allocated_storage_is_omitted_from_terraform_serialization(
    source_config: dict,
) -> None:
    """Do not serialize null or omitted storage."""
    mod_input = input_data({"data": source_config})
    if "allocated_storage" not in source_config:
        mod_input["data"].pop("allocated_storage")
    model = AppInterfaceInput.model_validate(mod_input)
    tf_model = TerraformModuleData(ai_input=model).model_dump(exclude_none=True)

    assert "allocated_storage" not in tf_model["rds_instance"]


@pytest.mark.parametrize(
    ("instance_config", "default_output"),
    [
        pytest.param({}, "configured_database", id="standalone"),
        pytest.param(
            {"replicate_source_db": "source", "db_name": "must_not_be_sent"},
            None,
            id="direct-replica",
        ),
        pytest.param(
            {
                "replica_source": {"identifier": "source", "region": "us-east-1"},
                "db_name": "must_not_be_sent",
            },
            None,
            id="replica-source",
        ),
    ],
)
@pytest.mark.parametrize(
    "output_override",
    [
        pytest.param(None, id="default"),
        pytest.param("published_database", id="override"),
    ],
)
def test_database_name_is_published_for_standalone_instances_and_replicas(
    instance_config: dict,
    default_output: str | None,
    output_override: str | None,
) -> None:
    """Keep the inherited replica name unless an explicit override is supplied."""
    model = input_object({
        "data": {
            "name": "configured_database",
            "output_resource_db_name": output_override,
            **instance_config,
        }
    })
    tf_vars = TerraformModuleData(ai_input=model).model_dump(exclude_none=True)

    assert tf_vars.get("output_resource_db_name") == (output_override or default_output)
    assert tf_vars["rds_instance"].get("db_name") == default_output


@pytest.mark.parametrize(
    "engine",
    [
        pytest.param(None, id="unset-engine"),
        pytest.param("postgres", id="explicit-engine"),
    ],
)
@pytest.mark.parametrize(
    ("output_config", "expected_output"),
    [
        pytest.param({}, "legacy_name", id="name"),
        pytest.param(
            {"output_resource_db_name": "restored_database"},
            "restored_database",
            id="override",
        ),
    ],
)
def test_snapshot_restore_database_name_is_output_only(
    engine: str | None, output_config: dict[str, str], expected_output: str
) -> None:
    """Keep the restored database name out of the AWS resource arguments."""
    source = input_data({
        "data": {
            "snapshot_identifier": "test-snapshot",
            "db_name": "must_not_be_sent",
            "name": "legacy_name",
            **output_config,
        }
    })
    if engine is None:
        source["data"].pop("engine")
    else:
        source["data"]["engine"] = engine

    model = AppInterfaceInput.model_validate(source)
    tf_vars = json.loads(
        TerraformModuleData(ai_input=model).model_dump_json(exclude_none=True)
    )

    assert "db_name" not in tf_vars["rds_instance"]
    assert "output_resource_db_name" not in tf_vars["rds_instance"]
    assert tf_vars["output_resource_db_name"] == expected_output
    if engine is None:
        assert "engine" not in tf_vars["rds_instance"]
    else:
        assert tf_vars["rds_instance"]["engine"] == engine


@pytest.mark.parametrize("engine", ["oracle-ee", "sqlserver-se"])
@pytest.mark.parametrize("output_override", [None, "published_database"])
def test_supported_snapshot_restore_passes_database_name_to_aws(
    engine: str, output_override: str | None
) -> None:
    """Use db_name for the restore and allow a separate published name."""
    model = input_object({
        "data": {
            "snapshot_identifier": "test-snapshot",
            "engine": engine,
            "name": None,
            "db_name": "restored_database",
            "output_resource_db_name": output_override,
        }
    })
    tf_vars = TerraformModuleData(ai_input=model).model_dump(exclude_none=True)

    assert tf_vars["rds_instance"]["db_name"] == "restored_database"
    assert tf_vars["output_resource_db_name"] == (
        output_override or "restored_database"
    )
