# Wireguard

This role creates a wireguard VPN between a group of servers. Each server in the host group can connect to each other node.

## Configuration

To configure the role, you need to set the required variables in your Ansible playbook or inventory. The following variables are required:

- `wireguard_host_ipv6_address`: The IPv6 address (with CIDR) which can be used to access the node. If left blank, Ansible will use host facts to fill the address.
- `host_ipv4_address`: The IPv4 address of the host.
- `wireguard_interface_address`: The address of the node inside the network.
- `wireguard_pubkey`: The public key for Wireguard.
- `wireguard_privkey`: The private key for Wireguard.
- `wireguard_hostgroup`: The host group from your inventory which contains all the hosts that should be connected to each other.

Default variables can be found in the `defaults/main.yml` file.

### Variables that have to be configured:

```
# IPv6 address (with CIDR!) which can be used to access the node - If left blank, ansible will use host facts to fill the address.
wireguard_host_ipv6_address:
host_ipv4_address:

# Address of the node inside the network.
wireguard_interface_address: "fcfe:0:0:0:0:0:a:1"

# Wireguard Keys - Automatically generated!
wireguard_pubkey: 
wireguard_privkey: 
```

You have to define a host group from your inventory which contains all the hosts that should be connected to each other:
```
wireguard_hostgroup: "{{ groups.<group_name_here> }}"
```

## How configuration changes are applied

When `/etc/wireguard/wg0.conf` changes, the role does not restart the tunnel. It runs
`wg syncconf wg0 <(wg-quick strip wg0)`, which changes only what differs from the running interface, so the sessions of
unchanged peers keep running and no traffic is interrupted. Adding or removing a host, changing a key, an endpoint or the
port are applied this way.

`wg syncconf` does not apply the settings that only `wg-quick` understands: `Address`, `DNS`, `MTU`, `Table`, `PreUp`,
`PostUp`, `PreDown`, `PostDown` and `SaveConfig`. The role only uses `Address` of these, so it handles that one itself:

| Situation | What the role does |
|-----------|--------------------|
| The interface `wg0` does not exist (first install, or the tunnel was stopped) | Starts `wg-quick@wg0.service`. |
| The address in `wg0.conf` is not the address on the interface (`wireguard_interface_address` changed) | Restarts `wg-quick@wg0.service`. The tunnel is down for a moment. |
| Anything else | Applies the file live and adds the routes of peers that are new. |

`wg-quick` adds one route per `AllowedIPs` entry only when it brings the interface up, so the role adds the routes of new
peers itself. The routes of removed peers stay until the next restart of the tunnel; they lead into the interface without a
peer, so the traffic to the removed host is dropped, as it was before.

## Preshared keys (optional)

WireGuard authenticates and exchanges keys with Curve25519, which a quantum computer would break. An attacker who records
the traffic today could then read it later. A preshared key (PSK) is mixed into the handshake and is symmetric, so it keeps
the traffic of the tunnel confidential even then, at no cost in speed.

Set `wireguard_preshared_keys` to a dictionary with **one key for every pair of hosts**. The key of a pair is the two
inventory hostnames in ascending byte order (the order of Python's `sorted`, upper case before lower case), joined with `|`:

```yaml
wireguard_preshared_keys:
  artemis-agent01|artemis-node01: "base64 key"
  artemis-agent01|artemis-proxy: "base64 key"
  artemis-node01|artemis-proxy: "base64 key"
```

The role renders `PresharedKey = ...` into the `[Peer]` section of the other host of each pair (not for the host itself),
fails with the list of missing pairs if one is absent, and then writes `/etc/wireguard/wg0.conf` with mode `0600` and
without logging its content. With the default (`{}`) nothing changes: the same file with the same mode (`0644`).

Keep the dictionary in a vault and reference it from the group variables of the hosts, for example
`wireguard_preshared_keys: "{{ lookup('hashi_vault', 'artemis/data/<installation>/wireguard-preshared-keys') }}"`.
Generate it with `host_var_gen.py`:

```
# New installation: also writes vault_preshared_keys.json (mode 0600) and references it in the host_var files
python3 host_var_gen.py --hostprefix artemis_ --hostsuffix .ase.in.tum.de --preshared-keys

# Existing installation: only the keys, for the inventory hostnames listed in hosts.txt (one per line)
python3 host_var_gen.py --preshared-keys-only hosts.txt
```

Store the content of `vault_preshared_keys.json` in the vault and delete the file.

### Rolling them out

1. Make sure the role already applies changes live (see above), otherwise the first run restarts the tunnels of all hosts.
2. Set `wireguard_preshared_keys` for **all hosts of the group** and run the playbook **once against all of them**, with
   enough forks that the hosts are updated within a few seconds of each other (`ansible-playbook --forks 40 ...`).
   Do not roll the hosts out one after the other over minutes.
3. Verify on a host: `wg show wg0` lists `preshared key: (hidden)` for every peer, and
   `wg show wg0 latest-handshakes` shows recent times for the peers you talk to. To see a handshake with the new keys
   without waiting for the next rekey: `wg set wg0 peer <public key> remove` followed by
   `wg syncconf wg0 <(wg-quick strip wg0)` on one host, and a `ping -6` to that peer.

Why the order matters: both ends of a tunnel must have the same key, but a running tunnel keeps its session keys until the
next handshake (WireGuard rekeys after 120 seconds and rejects the old keys after 180 seconds). If all hosts have the new
configuration before that, nothing is interrupted. A host that has the key while its peer does not cannot complete the next
handshake, and the traffic between the two stops until the peer is updated. After that the tunnel recovers on the next
handshake attempt, which WireGuard repeats every few seconds (about 3 seconds in a test).

### Rolling back

Remove `wireguard_preshared_keys` (or set it to `{}`) and run the playbook against all hosts again. The role removes the keys
from the running interfaces, because `wg syncconf` alone would keep them, and writes the file with mode `0644` again.

## Example Usage

Here is an example playbook:

```yaml
- hosts: wireguard
  roles:
    - role: ls1intum.wireguard
      vars:
        wireguard_host_ipv6_address: "fcfe:0:0:0:0:0:a:1/128"
        host_ipv4_address: "192.168.1.1"
        wireguard_interface_address: "fcfe:0:0:0:0:0:a:1"
        wireguard_pubkey: "your_public_key"
        wireguard_privkey: "your_private_key"
        wireguard_hostgroup: "{{ groups.yourgroup }}"
```

## Automatic `host_var` generation

This role contains a python script to generate the `host_var` files. Make sure to install the wireguard tools first - The python script uses the `wg` command to generate the keys.

You have to configure the host prefix for your variables.

```
python3 host_var_gen.py --hostprefix artemis_ --hostsuffix .ase.in.tum.de
```
This will generate:
```
artemis_broker.ase.in.tum.de.yml
artemis_db.ase.in.tum.de.yml
artemis_node.ase.in.tum.de.yml
artemis_proxy.ase.in.tum.de.yml
artemis_storage.ase.in.tum.de.yml
```

You can specify the desired number of hosts with the script - Consult the script help for details:

```
python3 host_var_gen.py -h
```

## Manual Key generation

The wireguard keys can be generated by hand with:
```
wg genkey | tee peer_A.priv | wg pubkey > peer_A.pub
```
