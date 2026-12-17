import argparse
import json
import subprocess
import sys


NAMESPACE = "highload"


def kubectl(*args):
    result = subprocess.run(
        ["kubectl", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def resource(kind, name):
    return json.loads(kubectl("get", kind, name, "-n", NAMESPACE, "-o", "json"))


def exists(kind, name):
    return subprocess.run(
        ["kubectl", "get", kind, name, "-n", NAMESPACE],
        capture_output=True,
        text=True,
    ).returncode == 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release")
    args = parser.parse_args()
    release = args.release
    if release is None and not exists("deployment", "catalog"):
        release = "shop"
    deployment_name = f"{release}-catalog" if release else "catalog"
    service_name = f"{release}-catalog" if release else "catalog-service"
    hpa_name = f"{release}-catalog" if release else "catalog-hpa"
    deployment = resource("deployment", deployment_name)
    service = resource("service", service_name)
    hpa = resource("hpa", hpa_name)
    ready = deployment["status"].get("readyReplicas", 0)
    desired = deployment["status"].get("replicas", 0)
    endpoint_slices = json.loads(kubectl(
        "get",
        "endpointslice",
        "-n",
        NAMESPACE,
        "-l",
        f"kubernetes.io/service-name={service_name}",
        "-o",
        "json",
    ))
    addresses = sum(
        len(endpoint.get("addresses", []))
        for item in endpoint_slices["items"]
        for endpoint in item.get("endpoints", [])
        if endpoint.get("conditions", {}).get("ready", False)
    )
    checks = {
        "deployment_ready": ready >= 2 and ready == desired,
        "service_cluster_ip": service["spec"].get("clusterIP") not in {None, "None"},
        "service_endpoints": addresses >= 2,
        "hpa_min_replicas": hpa["spec"]["minReplicas"] == 2,
        "hpa_max_replicas": hpa["spec"]["maxReplicas"] == 6,
    }
    print(json.dumps({
        "ready_replicas": ready,
        "desired_replicas": desired,
        "service_endpoints": addresses,
        "checks": checks,
    }, indent=2))
    if not all(checks.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
