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
if bindings != [("caddy", "127.0.0.1", "19081", 8088, "tcp")]:
    sys.exit("Deployment stopped: Recaps must use only the loopback tunnel origin")
if services["caddy"]["environment"].get("RECAPS_DOMAIN") != ":8088":
    sys.exit("Invalid internal gateway address")
for name in ("api", "stream", "worker", "migrate"):
    env = services[name]["environment"]
    if env.get("APP_ENV") != "prod" or env.get("QUEUE_MODE") != "rq":
        sys.exit("Missing production settings")
print("Recaps origin verified on 127.0.0.1:19081")
