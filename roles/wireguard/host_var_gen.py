import argparse
import itertools
import json
import os
import subprocess

HOST_TYPES = ["node", "agent", "db", "broker", "proxy", "storage"]

# Used for the ipv6 address generation. (e.g. broker -> ::b:1)
HOST_TYPE_NETWORKS = ["a", "affe", "d", "b", "f", "9"]

MAPPPING = dict(zip(HOST_TYPES, HOST_TYPE_NETWORKS))


def gen_key():
    privkey = subprocess.check_output(
        "wg genkey", shell=True).decode("utf-8").strip()
    pubkey = subprocess.check_output(
        f"echo '{privkey}' | wg pubkey", shell=True).decode("utf-8").strip()
    return (pubkey, privkey)


def gen_psk():
    return subprocess.check_output(["wg", "genpsk"]).decode("utf-8").strip()


def gen_preshared_keys(hostnames):
    """One preshared key for every pair of different hosts. The key of a pair is the two inventory hostnames in
    ascending byte order (Python `sorted`, Jinja `sort(case_sensitive=true)`), joined with "|", which is what the role looks up (wireguard_preshared_keys)."""
    return {"|".join(pair): gen_psk() for pair in itertools.combinations(sorted(set(hostnames)), 2)}


def store_host_var_file(pub, priv, h_type, host_id, filename, preshared_keys=False):
    print(pub, priv, host_id, filename)

    content = f"""
# IPv6 address (with CIDR!) which can be used to access the node - If left blank, ansible will use host facts to fill the address.
wireguard_host_ipv6_address:
host_ipv4_address:

# Address of the node inside the network.
wireguard_interface_address: "fcfe:0:0:0:0:0:{MAPPPING[h_type]}:{host_id}"

# Wireguard Keys - Automatically generated!
wireguard_pubkey: {pub}
wireguard_privkey: "{{{{ lookup('hashi_vault', 'artemis/data/TODO/wireguard').get('privkey_{h_type}{host_id:02d}') }}}}"
"""

    if preshared_keys:
        content += """
# Preshared keys of all pairs of hosts (see README.md) - generated with --preshared-keys, stored in the vault.
wireguard_preshared_keys: "{{ lookup('hashi_vault', 'artemis/data/TODO/wireguard-preshared-keys') }}"
"""

    if h_type == "node":
        content += f"\nnode_id: {host_id}\n"

    if h_type == "agent":
        content += f"\nnode_id: 1{host_id:03d}\n"
        content += f"node_short_name: artemis-build-agent-{host_id}\n"
        content += f"node_display_name: Artemis Build Agent {host_id}\n"

    with open(f"{filename}.yml", 'w') as f:
        f.writelines(content)


def write_preshared_keys(hostnames):
    # The file holds secrets: only the owner may read it.
    with open("vault_preshared_keys.json", 'w', opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        json.dump(gen_preshared_keys(hostnames), f, ensure_ascii=False, indent=4)


def main():
    parser = argparse.ArgumentParser(
        description="Generate ansible host_vars for artemis wireguard role")

    # Add arguments for each HOST_TYPES entry:
    for h_type in HOST_TYPES:
        parser.add_argument(f"--{h_type}", type=int, default=1,
                            help=f"Number of {h_type} nodes to generate")

    parser.add_argument('--hostprefix', type=str,
                        help="Hostname prefix which is used to generate host_var files. (e.g. artemis_ -> artemis_proxy, artemis_node1)")

    parser.add_argument('--hostsuffix', type=str,
                        help="Hostname suffix which is used to generate host_var files. (e.g. .test.com -> proxy.test.com, node1.test.com)")

    parser.add_argument('--preshared-keys', action='store_true',
                        help="Also generate a preshared key for every pair of hosts (vault_preshared_keys.json) and reference it in the host_var files.")

    parser.add_argument('--preshared-keys-only', type=str, metavar='HOSTS_FILE',
                        help="Only generate the preshared keys (vault_preshared_keys.json) for an existing installation: HOSTS_FILE lists the inventory hostnames "
                             "of the wireguard group, one per line. No keys or host_var files are generated or changed.")

    args = vars(parser.parse_args())

    if args['preshared_keys_only']:
        with open(args['preshared_keys_only']) as f:
            hostnames = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        write_preshared_keys(hostnames)
        return

    if not args['hostprefix'] or not args['hostsuffix']:
        parser.error("--hostprefix and --hostsuffix are required (unless --preshared-keys-only is used)")

    prefix = args['hostprefix']
    suffix = args['hostsuffix']
    hostnames = []

    vault_json = {}

    # Iterate over all host types
    for h_type in HOST_TYPES:

        number_of_nodes = args[h_type]

        # Check how many nodes have to be created - If only one node is needed omit id
        if number_of_nodes > 1:
            # Iterate over number of nodes in current type
            for i in range(number_of_nodes):

                pub, priv = gen_key()
                vault_json[f"privkey_{h_type}{i + 1:02d}"] = priv
                hostname = prefix + h_type + f"{i + 1:02d}" + suffix
                hostnames.append(hostname)
                store_host_var_file(pub, priv, h_type, i + 1, hostname,
                                    args['preshared_keys'])
        else:
            pub, priv = gen_key()
            vault_json[f"privkey_{h_type}01"] = priv
            hostname = prefix + h_type + suffix
            hostnames.append(hostname)
            store_host_var_file(pub, priv, h_type, 1, hostname,
                                args['preshared_keys'])

    with open(f"vault.json", 'w') as f:
            json.dump(vault_json, f, ensure_ascii=False, indent=4)

    if args['preshared_keys']:
        write_preshared_keys(hostnames)

    print("Files Written")


main()
