# External Resources RDS Module

External Resources module to provision and manage RDS instances in AWS with App-Interface.

## Tech stack

* Terraform
* AWS provider
* Random provider
* Python 3.12
* Pydantic

## Development

Ensure `uv` is installed.

Prepare local development environment:

```shell
make dev
```

This will auto create a `venv`, to activate in shell:

```shell
source .venv/bin/activate
```

The commands below assume this virtual environment is active; `erv2-itest` is
installed as a development dependency.

### Manage Terraform Providers

* update versions in [versions.tf](./module/versions.tf)
* refresh [.terraform.lock.hcl](./module/.terraform.lock.hcl) with:

  ```shell
  make providers-lock
  ```

## Debugging

Export `input.json` via `qontract-cli` and place it in the current project root dir.

```shell
qontract-cli --config $CONFIG external-resources --provisioner $PROVISIONER --provider $PROVIDER --identifier $IDENTIFIER get-input > input.json
```

Get `credentials`

```shell
qontract-cli --config $CONFIG external-resources --provisioner $PROVISIONER --provider $PROVIDER --identifier $IDENTIFIER get-credentials > credentials
```

Optional config `.env`:

```shell
cp .env.example .env
```

Populate `.env` values with absolute path

Export to current shell

```shell
export $(cat .env | xargs)
```

### Database name

For standalone instances and snapshot restores, ERv2 publishes `name` as
`db_name` by default. Set `output_resource_db_name` to override the published
value.

For a snapshot restore, supply one of these fields with the database name in
the snapshot. For Oracle or SQL Server snapshots, you can explicitly set the
`engine` and supply `db_name` as the RDS restore argument. ERv2 publishes
that name unless `output_resource_db_name` is set.

Read replicas publish the provider-reported database name unless
`output_resource_db_name` is set. Standalone instances also use the
provider-reported name when both `name` and the override are omitted.

### Integration tests

See [integration-tests/README.md](integration-tests/README.md) for scenario
setup, prerequisites, run commands, and cleanup instructions.

### On Host

Generate terraform config.

```shell
generate-tf-config
```

Ensure AWS credentials set in current shell, then use `terraform` to verify.

```shell
cd module
terraform init
terraform plan -out=plan
terraform show -json plan > plan.json
```

Test hooks

```shell
hooks/post_plan.py
```

### In Container

Build image first

```shell
make build
```

Start container

```shell
docker run --rm -ti \
  --entrypoint /bin/bash \
  -v $PWD/input.json:/inputs/input.json:Z \
  -v $PWD/credentials:/credentials:Z \
  -e AWS_SHARED_CREDENTIALS_FILE=/credentials \
  -e WORK=/tmp/work \
  er-aws-rds:prod
```

Run the whole process

```shell
./entrypoint.sh
```
