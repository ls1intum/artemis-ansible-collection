# services_node

Runs small companion services of Artemis with Docker Compose on one host: the stateless PlantUML renderer and the
JPlag worker today, and any further service that you describe in `services_node_extra_services`. The host is a
**services node**: it runs no Artemis core and is not an upstream of the `proxy` role.

| Service | Image | Reached by | Port |
| --- | --- | --- | --- |
| PlantUML renderer | `ghcr.io/ls1intum/artemis-plantuml` | cores and AI workers, over HTTP | `services_node_plantuml_port` (8079) on `services_node_bind_address` |
| JPlag worker | `ghcr.io/ls1intum/artemis-jplag` | none, it dials the Valkey store | none |

## Requirements

- Docker Engine with the Compose plugin 2.20 or newer. Install it before this role, for example with
  `geerlingguy.docker` and `docker_install_compose: true`. The role checks the version.
- A host on the WireGuard network of the cluster (`wireguard` role). The node and default firewall rules of the
  `firewall` role accept every connection on `wg0`, so the renderer needs no extra rule for the cores.
- The Docker daemon must be able to pull from `ghcr.io`. Behind a forward proxy, configure the daemon proxy, for
  example with `tomereli.proxy` and `install_docker_service_proxy: true`.
- For the JPlag worker, the Valkey role with `valkey_jplag_password` set.

## How a host is laid out

```text
/opt/services/
  compose.yaml            includes every file below services.d
  services.d/
    plantuml.yml          renderer replicas and the gateway that publishes the port
    plantuml-gateway.conf only /health, /render/svg, /render/png, /validate, 64 KiB bodies
    jplag.yml             worker replicas
    jplag.env             store URL and credentials, readable by root only
    <name>.yml            one file for each entry of services_node_extra_services
```

A service that is disabled or removed from `services_node_extra_services` disappears from the project on the next
run (`remove_orphans`). Operate it with the plain Compose CLI:

```bash
cd /opt/services
sudo docker compose ps
sudo docker compose logs -f jplag
```

## Wiring the rest of the cluster

```yaml
# services node
services_node_bind_address: "{{ wireguard_interface_address }}"   # the default
services_node_jplag_redis_password: "{{ lookup('hashi_vault', ...) }}"

# every core node, and every host with the ai_worker role
artemis_plantuml_url: "http://[{{ hostvars[groups.services[0]].wireguard_interface_address }}]:8079"
ai_worker_plantuml_url: "{{ artemis_plantuml_url }}"

# the Valkey host, same name and password as the worker
valkey_jplag_password: "{{ services_node_jplag_redis_password }}"
```

The cores need no setting for JPlag. With the Redis distributed data provider they send checks to the workers of the
same store automatically. Without a worker a check ends with HTTP 503.

## Decisions worth knowing

- **The renderer has no authentication.** It is published on the WireGuard address only. Do not set
  `services_node_bind_address` to a public address.
- **The JPlag worker uses the host network by default.** Containers get no IPv6 address from Docker's default
  bridge, and the production hosts and the store have only IPv6 addresses. The worker opens no port, so the host
  network exposes nothing. It still runs with a read-only root file system, no capabilities and a memory limit.
- **The worker has its own Valkey user.** It can only touch `artemis:jplag:*`, see `valkey_jplag_acl_rules` of the
  `valkey` role. `ACL LOG` shows one denied `EVAL` on a key named `test1` each time a worker connects. The client sends
  it itself, and the worker runs normally; do not grant that key to silence it.
- **Versions travel together.** The worker and the cores exchange a versioned format, so update the worker in the same
  run that updates the cores. A check that runs during the switch fails and keeps its previous results.
- **The renderer is stateless.** Add replicas with `services_node_plantuml_replicas`, or run a second services node and
  put both behind one address.

## Adding another service

```yaml
services_node_extra_services:
  hello:
    services:
      hello:
        image: docker.io/library/hello-world:latest
        restart: unless-stopped
```

The value is a complete Compose file. Names of services, networks and volumes must not collide with other files,
because Compose merges them into one project.

## Tests

`tests/services-node.yml` renders every file and checks the published address, the confinement of the containers and the
clean-up lists.
