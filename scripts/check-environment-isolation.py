"""Compare two running Recaps Compose projects and print booleans only."""

import argparse
import json
import re
import subprocess
from urllib.parse import unquote, urlsplit

SERVICES = ("api", "stream", "worker", "postgres", "redis")
APP_SERVICES = ("api", "stream", "worker")
KEY_PATTERN = re.compile(r"(^|_)(PASSWORD|TOKEN|SECRET|KEY|DSN)(_|$)")


def docker(*arguments):
    result = subprocess.run(
        ["docker", *arguments], capture_output=True, check=True, timeout=15
    )
    return result.stdout


def read_project(project):
    ids = docker(
        "ps", "-q", "--filter", f"label=com.docker.compose.project={project}"
    ).split()
    if not ids:
        return {}
    containers = {}
    for entry in json.loads(
        docker("inspect", "--type", "container", *(key.decode() for key in ids))
    ):
        labels = entry["Config"].get("Labels") or {}
        service = labels.get("com.docker.compose.service")
        if (
            service not in SERVICES
            or labels.get("com.docker.compose.project") != project
        ):
            continue
        if service in containers or not entry["State"]["Running"]:
            raise ValueError("Expected one running container per audited service")
        containers[service] = entry
    return containers


def environment(container):
    return dict(
        value.split("=", 1) for value in container["Config"]["Env"] if "=" in value
    )


def config_path(container):
    labels = container["Config"]["Labels"]
    return labels.get("com.docker.compose.project.working_dir")


def network_ids(container):
    endpoints = container["NetworkSettings"]["Networks"]
    return {item["NetworkID"] for item in endpoints.values() if item.get("NetworkID")}


def mounts(container, destination):
    return {
        entry["Source"]
        for entry in container["Mounts"]
        if entry["Destination"] == destination
    }


def connection(env, key):
    return urlsplit(env.get(key, ""))


def find_secrets(environments):
    secrets = {}
    for service, env in environments.items():
        for name, value in env.items():
            if value and KEY_PATTERN.search(name):
                secrets[service, name] = value
        for key in ("DATABASE_URL", "REDIS_URL"):
            url = connection(env, key)
            if url.password:
                secrets[service, key + "_PASSWORD"] = unquote(url.password)
    return secrets


def compare(primary, staging):
    available = {
        name: set(SERVICES) <= set(values)
        for name, values in (("production", primary), ("staging", staging))
    }
    if not all(available.values()):
        return {"result": "not_tested", "projects_present": available}

    prod_env, stage_env = (
        {s: environment(stack[s]) for s in SERVICES} for stack in (primary, staging)
    )
    a, b = (values["api"] for values in (prod_env, stage_env))
    checks = {}
    pdir, sdir = config_path(primary["api"]), config_path(staging["api"])
    checks["separate_compose_directories"] = bool(pdir and sdir and pdir != sdir)
    checks["separate_app_networks"] = all(
        network_ids(stack[service])
        for stack in (primary, staging)
        for service in SERVICES
    ) and not set.union(*(network_ids(primary[s]) for s in SERVICES)) & set.union(
        *(network_ids(staging[s]) for s in SERVICES)
    )
    checks["consistent_services"] = all(
        env[service].get(key) == env["api"].get(key) and env["api"].get(key)
        for env in (prod_env, stage_env)
        for service in APP_SERVICES
        for key in (
            "DATABASE_URL",
            "REDIS_URL",
            "S3_ENDPOINT",
            "S3_BUCKET",
            "STORAGE_SIGNING_SECRET",
        )
    )
    # This proof only accepts the Compose layout it can actually verify.
    # A hosted DB, external Redis or ambiguous alias requires an operator check.
    checks["database_on_each_project_network"] = all(
        connection(env["api"], "DATABASE_URL").hostname == "postgres"
        and all(
            network_ids(stack[s]) & network_ids(stack["postgres"]) for s in APP_SERVICES
        )
        for env, stack in ((prod_env, primary), (stage_env, staging))
    )
    checks["redis_on_each_project_network"] = all(
        connection(env["api"], "REDIS_URL").hostname == "redis"
        and all(
            network_ids(stack[s]) & network_ids(stack["redis"]) for s in APP_SERVICES
        )
        for env, stack in ((prod_env, primary), (stage_env, staging))
    )
    for service, destination in (
        ("postgres", "/var/lib/postgresql/data"),
        ("redis", "/data"),
    ):
        left, right = (
            mounts(primary[service], destination),
            mounts(staging[service], destination),
        )
        checks[f"{service}_volumes_separate"] = bool(
            left and right and not left & right
        )

    checks["separate_bucket_names"] = bool(
        a.get("S3_BUCKET")
        and b.get("S3_BUCKET")
        and a["S3_BUCKET"] != b["S3_BUCKET"]
        and all(env.get("S3_ENDPOINT", "").startswith("https://") for env in (a, b))
    )
    checks["required_secrets_present"] = all(
        env.get("S3_ACCESS_KEY")
        and env.get("S3_SECRET_KEY")
        and connection(env, "DATABASE_URL").password
        and connection(env, "REDIS_URL").password
        and len(env.get("STORAGE_SIGNING_SECRET", "").strip()) >= 32
        for env in (a, b)
    )
    left, right = find_secrets(prod_env), find_secrets(stage_env)
    checks["no_reused_configured_credentials"] = not set(left.values()) & set(
        right.values()
    )
    checks = {name: bool(result) for name, result in checks.items()}
    return {
        "result": "pass" if all(checks.values()) else "fail",
        "checks": checks,
        "scope": "same-host Docker metadata and configured credentials",
        "live_session_and_bucket_access": "not_tested",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", required=True)
    parser.add_argument("--staging", required=True)
    args = parser.parse_args()
    names = [args.production, args.staging]
    if len(set(names)) != 2 or any(
        not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", n) for n in names
    ):
        parser.error("Expected distinct Compose project names")
    try:
        report = compare(*(read_project(name) for name in names))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        # Do not surface Docker output, parsed URLs or exception values.
        report = {
            "result": "not_tested",
            "reason": "runtime inventory unavailable or invalid",
        }
    print(json.dumps(report, indent=2))
    return 0 if report["result"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
