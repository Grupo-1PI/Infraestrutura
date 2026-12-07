#!/usr/bin/env python3
"""Remove this project's named AWS resources when its Terraform state is gone."""

import json
import os
import subprocess
import sys
import time


REGION = "us-east-1"


def aws_command(service, operation, *arguments, optional_errors=()):
    command = [
        "aws",
        service,
        operation,
        *arguments,
        "--region",
        REGION,
        "--output",
        "json",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        if any(error in result.stderr for error in optional_errors):
            return None
        raise RuntimeError(
            f"AWS command failed ({service} {operation}): {result.stderr.strip()}"
        )
    return result.stdout


def aws_json(service, operation, *arguments, optional_errors=()):
    output = aws_command(
        service, operation, *arguments, optional_errors=optional_errors
    )
    return json.loads(output) if output else {}


def tagged_filter(*values):
    return "Name=tag:Name,Values=" + ",".join(values)


def find_vpc():
    vpcs = aws_json(
        "ec2",
        "describe-vpcs",
        "--filters",
        tagged_filter("vpc-taotenshin"),
    ).get("Vpcs", [])
    if len(vpcs) > 1:
        raise RuntimeError("More than one VPC is tagged Name=vpc-taotenshin.")
    return vpcs[0]["VpcId"] if vpcs else None


def delete_rds(final_snapshot):
    instances = aws_json(
        "rds",
        "describe-db-instances",
        "--db-instance-identifier",
        "rds-taotenshin-db",
        optional_errors=("DBInstanceNotFound",),
    ).get("DBInstances", [])
    for instance in instances:
        identifier = instance["DBInstanceIdentifier"]
        if instance["DBInstanceStatus"] != "deleting":
            print(
                f"Deleting RDS instance {identifier}; preserving final snapshot "
                f"{final_snapshot}.",
                flush=True,
            )
            aws_command(
                "rds",
                "delete-db-instance",
                "--db-instance-identifier",
                identifier,
                "--no-skip-final-snapshot",
                "--final-db-snapshot-identifier",
                final_snapshot,
            )
        aws_command("rds", "wait", "db-instance-deleted", "--db-instance-identifier", identifier)

    for service, operation, argument, value, missing in (
        (
            "rds",
            "delete-db-subnet-group",
            "--db-subnet-group-name",
            "taotenshin-db-subnet-group",
            "DBSubnetGroupNotFound",
        ),
        (
            "rds",
            "delete-db-parameter-group",
            "--db-parameter-group-name",
            "taotenshin-mysql80-utf8mb4",
            "DBParameterGroupNotFound",
        ),
    ):
        aws_command(service, operation, argument, value, optional_errors=(missing,))


def delete_efs():
    filesystems = aws_json("efs", "describe-file-systems").get("FileSystems", [])
    for filesystem in filesystems:
        tags = {tag["Key"]: tag["Value"] for tag in filesystem.get("Tags", [])}
        if tags.get("Name") != "efs-taotenshin":
            continue
        filesystem_id = filesystem["FileSystemId"]
        targets = aws_json(
            "efs",
            "describe-mount-targets",
            "--file-system-id",
            filesystem_id,
            optional_errors=("FileSystemNotFound",),
        ).get("MountTargets", [])
        for target in targets:
            target_id = target["MountTargetId"]
            if target["LifeCycleState"] != "deleting":
                aws_command(
                    "efs",
                    "delete-mount-target",
                    "--mount-target-id",
                    target_id,
                    optional_errors=("MountTargetNotFound",),
                )
            aws_command(
                "efs",
                "wait",
                "mount-target-deleted",
                "--mount-target-id",
                target_id,
                optional_errors=("MountTargetNotFound",),
            )
        aws_command(
            "efs",
            "delete-file-system",
            "--file-system-id",
            filesystem_id,
            optional_errors=("FileSystemNotFound",),
        )


def delete_load_balancer():
    load_balancers = aws_json(
        "elbv2",
        "describe-load-balancers",
        "--names",
        "alb-taotenshin",
        optional_errors=("LoadBalancerNotFound",),
    ).get("LoadBalancers", [])
    for load_balancer in load_balancers:
        arn = load_balancer["LoadBalancerArn"]
        listeners = aws_json(
            "elbv2", "describe-listeners", "--load-balancer-arn", arn
        ).get("Listeners", [])
        for listener in listeners:
            aws_command("elbv2", "delete-listener", "--listener-arn", listener["ListenerArn"])
        aws_command("elbv2", "delete-load-balancer", "--load-balancer-arn", arn)
        aws_command("elbv2", "wait", "load-balancers-deleted", "--load-balancer-arns", arn)

    for name in ("tg-taotenshin-frontend", "tg-taotenshin-backend"):
        target_groups = aws_json(
            "elbv2",
            "describe-target-groups",
            "--names",
            name,
            optional_errors=("TargetGroupNotFound",),
        ).get("TargetGroups", [])
        for target_group in target_groups:
            aws_command(
                "elbv2",
                "delete-target-group",
                "--target-group-arn",
                target_group["TargetGroupArn"],
            )


def delete_instances():
    names = ("frontend-1", "frontend-2", "backend-1", "backend-2", "taotenshin-grafana")
    instances = aws_json(
        "ec2",
        "describe-instances",
        "--filters",
        tagged_filter(*names),
    )
    project_instances = [
        instance
        for reservation in instances.get("Reservations", [])
        for instance in reservation.get("Instances", [])
        if instance["State"]["Name"] != "terminated"
    ]
    instance_ids = [instance["InstanceId"] for instance in project_instances]
    ids_to_terminate = [
        instance["InstanceId"]
        for instance in project_instances
        if instance["State"]["Name"] != "shutting-down"
    ]
    if ids_to_terminate:
        print(
            f"Terminating project EC2 instances: {', '.join(ids_to_terminate)}",
            flush=True,
        )
        aws_command("ec2", "terminate-instances", "--instance-ids", *ids_to_terminate)
    if instance_ids:
        aws_command("ec2", "wait", "instance-terminated", "--instance-ids", *instance_ids)


def delete_lambdas():
    for name in (
        "taotenshin-combo-bronze-to-silver",
        "taotenshin-combo-silver-to-gold",
        "taotenshin-clinic-backup-aggregator",
    ):
        aws_command(
            "lambda",
            "delete-function",
            "--function-name",
            name,
            optional_errors=("ResourceNotFoundException",),
        )
    for name in (
        "/aws/lambda/taotenshin-combo-bronze-to-silver",
        "/aws/lambda/taotenshin-combo-silver-to-gold",
        "/aws/lambda/taotenshin-clinic-backup-aggregator",
    ):
        aws_command(
            "logs",
            "delete-log-group",
            "--log-group-name",
            name,
            optional_errors=("ResourceNotFoundException",),
        )


def delete_nat_gateways():
    gateways = aws_json(
        "ec2",
        "describe-nat-gateways",
        "--filter",
        tagged_filter("taotenshin-nat-gateway"),
    ).get("NatGateways", [])
    for gateway in gateways:
        gateway_id = gateway["NatGatewayId"]
        if gateway["State"] not in ("deleting", "deleted"):
            aws_command(
                "ec2",
                "delete-nat-gateway",
                "--nat-gateway-id",
                gateway_id,
                optional_errors=("NatGatewayNotFound",),
            )
        for _ in range(90):
            current = aws_json(
                "ec2",
                "describe-nat-gateways",
                "--nat-gateway-ids",
                gateway_id,
                optional_errors=("NatGatewayNotFound",),
            ).get("NatGateways", [])
            if not current or current[0]["State"] == "deleted":
                break
            time.sleep(10)
        else:
            raise RuntimeError(f"Timed out waiting for NAT gateway {gateway_id}.")


def delete_vpc_endpoints(vpc_id):
    if not vpc_id:
        return
    endpoints = aws_json(
        "ec2",
        "describe-vpc-endpoints",
        "--filters",
        f"Name=vpc-id,Values={vpc_id}",
        "Name=service-name,Values=com.amazonaws.us-east-1.s3",
    ).get("VpcEndpoints", [])
    endpoint_ids = [endpoint["VpcEndpointId"] for endpoint in endpoints]
    if endpoint_ids:
        aws_command("ec2", "delete-vpc-endpoints", "--vpc-endpoint-ids", *endpoint_ids)
        aws_command("ec2", "wait", "vpc-endpoint-deleted", "--vpc-endpoint-ids", *endpoint_ids)


def release_project_addresses():
    addresses = aws_json(
        "ec2",
        "describe-addresses",
        "--filters",
        tagged_filter("taotenshin-nat-eip", "taotenshin-grafana"),
    ).get("Addresses", [])
    for address in addresses:
        association_id = address.get("AssociationId")
        if association_id:
            aws_command("ec2", "disassociate-address", "--association-id", association_id)
        aws_command(
            "ec2",
            "release-address",
            "--allocation-id",
            address["AllocationId"],
            optional_errors=("InvalidAllocationID.NotFound",),
        )


def delete_network(vpc_id):
    if not vpc_id:
        print("Project VPC not found; skipping VPC resources.", flush=True)
        delete_project_internet_gateways(None)
        return

    route_tables = aws_json(
        "ec2",
        "describe-route-tables",
        "--filters",
        f"Name=vpc-id,Values={vpc_id}",
    ).get("RouteTables", [])
    for route_table in route_tables:
        for association in route_table.get("Associations", []):
            if association.get("Main") or not association.get("RouteTableAssociationId"):
                continue
            aws_command(
                "ec2",
                "disassociate-route-table",
                "--association-id",
                association["RouteTableAssociationId"],
                optional_errors=("InvalidAssociationID.NotFound",),
            )

    route_table_names = (
        "taotenshin-public-rt",
        "taotenshin-private-backend-rt",
        "taotenshin-private-db-rt",
    )
    named_route_tables = aws_json(
        "ec2",
        "describe-route-tables",
        "--filters",
        f"Name=vpc-id,Values={vpc_id}",
        tagged_filter(*route_table_names),
    ).get("RouteTables", [])
    for route_table in named_route_tables:
        aws_command(
            "ec2",
            "delete-route-table",
            "--route-table-id",
            route_table["RouteTableId"],
            optional_errors=("InvalidRouteTableID.NotFound",),
        )

    security_group_names = (
        "rds-sg",
        "efs-sg",
        "backend-sg",
        "frontend-sg",
        "alb-sg",
        "taotenshin-grafana-sg",
    )
    security_groups = aws_json(
        "ec2",
        "describe-security-groups",
        "--filters",
        f"Name=vpc-id,Values={vpc_id}",
        f"Name=group-name,Values={','.join(security_group_names)}",
    ).get("SecurityGroups", [])
    deletion_order = {name: index for index, name in enumerate(security_group_names)}
    for group in sorted(
        security_groups, key=lambda item: deletion_order[item["GroupName"]]
    ):
        aws_command(
            "ec2",
            "delete-security-group",
            "--group-id",
            group["GroupId"],
            optional_errors=("InvalidGroup.NotFound",),
        )

    subnet_names = (
        "public-subnet-1",
        "public-subnet-2",
        "private-backend-subnet-1",
        "private-backend-subnet-2",
        "private-db-subnet-1",
        "private-db-subnet-2",
    )
    subnets = aws_json(
        "ec2",
        "describe-subnets",
        "--filters",
        f"Name=vpc-id,Values={vpc_id}",
        tagged_filter(*subnet_names),
    ).get("Subnets", [])
    for subnet in subnets:
        aws_command(
            "ec2",
            "delete-subnet",
            "--subnet-id",
            subnet["SubnetId"],
            optional_errors=("InvalidSubnetID.NotFound",),
        )

    delete_project_internet_gateways(vpc_id)
    aws_command(
        "ec2",
        "delete-vpc",
        "--vpc-id",
        vpc_id,
        optional_errors=("InvalidVpcID.NotFound",),
    )

def delete_project_internet_gateways(vpc_id):
    gateways = aws_json(
        "ec2",
        "describe-internet-gateways",
        "--filters",
        tagged_filter("taotenshin-igw"),
    ).get("InternetGateways", [])
    for gateway in gateways:
        gateway_id = gateway["InternetGatewayId"]
        attachments = gateway.get("Attachments", [])
        for attachment in attachments:
            attached_vpc_id = attachment.get("VpcId")
            if attached_vpc_id != vpc_id:
                raise RuntimeError(
                    f"Project internet gateway {gateway_id} is attached to unexpected VPC {attached_vpc_id}."
                )
            aws_command(
                "ec2",
                "detach-internet-gateway",
                "--internet-gateway-id",
                gateway_id,
                "--vpc-id",
                attached_vpc_id,
                optional_errors=("Gateway.NotAttached",),
            )
        aws_command(
            "ec2",
            "delete-internet-gateway",
            "--internet-gateway-id",
            gateway_id,
            optional_errors=("InvalidInternetGatewayID.NotFound",),
        )


def main():
    account_id = os.environ["AWS_ACCOUNT_ID"]
    run_id = os.environ["GITHUB_RUN_ID"]
    run_attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    caller = aws_json("sts", "get-caller-identity")
    if caller.get("Account") != account_id:
        raise RuntimeError("AWS account changed after resolving the state bucket.")
    final_snapshot = f"rds-taotenshin-db-final-{run_id}-{run_attempt}"
    print(
        f"Starting state-less cleanup in account {account_id}, region {REGION}. "
        "External ECR repositories, LabRole, LabInstanceProfile, and RDS snapshots are preserved.",
        flush=True,
    )
    vpc_id = find_vpc()
    delete_rds(final_snapshot)
    delete_efs()
    delete_load_balancer()
    delete_instances()
    delete_lambdas()
    delete_nat_gateways()
    delete_vpc_endpoints(vpc_id)
    release_project_addresses()
    delete_network(vpc_id)
    print("Named project resources were removed. S3 buckets and their contents were preserved.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
