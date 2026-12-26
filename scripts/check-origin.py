"""Read the effective Docker Compose configuration without logging secrets."""
import json
import sys

services = json.load(sys.stdin)["services"]
bindings = []
for name, service in services.items():
    if service.get("network_mode") == "host":
        sys.exit("Deployment stopped: host networking is not allowed")
    for p in service.get("ports", []):
        bindings.append((name, p.get("host_ip"), str(p.get("published")),
                         p.get("target"), p.get("protocol", "tcp")))
if sys.argv[1:] == ["--oracle"]:
    expected = [("caddy", None, str(p), p, "tcp") for p in (80, 443)]
    if sorted(bindings, key=lambda b: b[3]) != expected:
        sys.exit("Only the HTTP and HTTPS gateway ports may be published")
else:
    if bindings != [("caddy", "127.0.0.1", "19081", 8088, "tcp")]:
        sys.exit("Use only the loopback tunnel origin for the small overlay")
    if services["caddy"]["environment"].get("RECAPS_DOMAIN") != ":8088":
        sys.exit("Invalid internal gateway address")
for name in ("postgres", "redis"):
    if set(services[name]["networks"]) != {"data"}:
        sys.exit("Private data network required")
for name in ("caddy", "web"):
    if set(services[name]["networks"]) != {"edge"}:
        sys.exit("Edge must stay isolated from data services")
gateway = services["caddy"]["networks"]["edge"]["ipv4_address"]
for name in ("api", "stream"):
    if "--forwarded-allow-ips=" + gateway not in services[name]["command"]:
        sys.exit("Only the internal Caddy address can be a trusted proxy")
redis = services["redis"]
if not redis["environment"].get("REDIS_PASSWORD") or not all(
    item in " ".join(redis["command"]) for item in ("requirepass", "noeviction", "--maxmemory")
):
    sys.exit("Redis authentication and memory limits are required")
for name in ("api", "stream", "worker", "migrate"):
    env = services[name]["environment"]
    if env.get("APP_ENV") != "prod" or env.get("QUEUE_MODE") != "rq":
        sys.exit("Missing production settings")
print("Recaps network and proxy policy verified")
