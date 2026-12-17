# Proxy

This role sets up nginx as a proxy or load balancer for Artemis.

## Configuration

To configure the role, you need to set the required variables in your Ansible playbook or inventory. The following variables are required:

- `servers`: A list of server configurations, including name, SSL certificate path, SSL certificate key path, and whether it is the default server.
- `redirects`: A list of redirect configurations, including name, SSL certificate path, SSL certificate key path, whether it is the default server, and the target URL.
- `proxy_available_nodes`: A list of nodes for load balancing, either defined as a host-group or manually listed.
- `proxy_target_port`: The service port on nodes for load balancing.
- `proxy_forward_ssh`: Whether to enable port forwarding for SSH Git communication with Artemis ICL LocalVC.
- `proxy_ssh_proxy_protocol`: Whether to announce the real SSH client to the Artemis nodes using the PROXY protocol. Defaults to `false`. Enable it only together with `version_control.localvc.ssh_proxy_protocol_trusted_sources` on the Artemis nodes; see [SSH behind a load balancer](#ssh-behind-a-load-balancer).
- `proxy_node_protocol`: The protocol used to communicate with nodes (either http or https).
- `proxy_mailto`: A valid mail address used for the /mailto endpoint.
- `proxy_resolver`: The resolver configuration for nginx.
- `proxy_worker_rlmmiit_nofile`: The worker_rlimit_nofile setting for nginx.
- `proxy_worker_connections`: The worker_connections setting for nginx.
- `proxy_server_names_hash_bucket_size`: The server_names_hash_bucket_size setting for nginx.
- `proxy_generate_dh_param`: Whether to generate DH parameters.
- `proxy_tls_groups`: TLS key exchange groups for the application and redirect virtual hosts. Defaults to `secp384r1`.
- `proxy_tls_protocols`: TLS versions for the application and redirect virtual hosts. Defaults to `TLSv1.2 TLSv1.3`.
- `proxy_tls_ciphers`: Cipher suites for TLS 1.2 connections. Defaults to the list the role always used. See [Tightening TLS 1.2](#tightening-tls-12).
- `proxy_tls13_ciphersuites`: Cipher suites for TLS 1.3 connections. Empty by default, which keeps the OpenSSL default. See [Restricting TLS 1.3 cipher suites and signature algorithms](#restricting-tls-13-cipher-suites-and-signature-algorithms).
- `proxy_tls_signature_algorithms`: Signature algorithms the proxy signs handshakes with. Empty by default, which keeps the OpenSSL default. See [Restricting TLS 1.3 cipher suites and signature algorithms](#restricting-tls-13-cipher-suites-and-signature-algorithms).
- `proxy_log_tls_details`: Whether to add the TLS version, cipher and key exchange group to the access log. Defaults to `false`. See [Logging the TLS version and key exchange group](#logging-the-tls-version-and-key-exchange-group).
- `proxy_worker_shutdown_timeout`: The `worker_shutdown_timeout` of nginx, for example `1h`. Empty by default, which keeps the nginx default of no limit. See [HTTP/3 after a reload](#http3-after-a-reload).
- `proxy_send_timeout`: The send timeout for nginx.
- `proxy_read_timeout`: The read timeout for nginx.
- `fastcgi_send_timeout`: The send timeout for FastCGI.
- `fastcgi_read_timeout`: The read timeout for FastCGI.
- `proxy_gzip_comp_level`: The `gzip_comp_level` of nginx, from 1 to 9. Defaults to `6`. It applies to the responses that nginx compresses itself, such as the JavaScript of the client, which Artemis does not compress; nginx's own default of 1 leaves that JavaScript much larger.
- `proxy_allowed_ranges`: Restricts Artemis to clients from the listed IP ranges; everyone else gets the maintenance page. Empty by default, which serves everyone. See [Restricting access to an IP range](#restricting-access-to-an-ip-range).
- `proxy_blocked_ranges`: Networks that are shut out entirely; their connections are closed without a response. Empty by default. See [Blocking a network](#blocking-a-network).
- `proxy_blocked_users`: HTTP user names that are shut out the same way. Empty by default. See [Blocking a network](#blocking-a-network).

Default variables can be found in the `defaults/main.yml` file.

### Variables that have to be configured:

```
servers: []
#   - name:
#     ssl_certificate_path:
#     ssl_certificate_key_path:
#     default_server: false

redirects: []
#   - name:
#     ssl_certificate_path:
#     ssl_certificate_key_path:
#     default_server: true
#     to: "{{ artemis_url }}"

# Nodes for load balancing; Either define a host-group or manually list all nodes
# proxy_available_nodes: "{{ groups.artemisnodes }}" # will not work anymore
proxy_available_nodes:
  - hostname: 127.0.0.1

# Service Port on nodes for load balancing; If differing for each node fall back to
# manual list of proxy_available_nodes and comment out proxy_target_port variable declaration
proxy_target_port: 8080

# Port forwarding configuration of Artemis nodes for SSH Git communication with Artemis ICL LocalVC
proxy_forward_ssh: true

# Announce the real ssh client to the Artemis nodes using the PROXY protocol.
# Only enable together with version_control.localvc.ssh_proxy_protocol_trusted_sources on the nodes.
proxy_ssh_proxy_protocol: false

# Protocol used to communicate with nodes (either http or https)
proxy_node_protocol: http

# Used for the /mailto enpoint - Has to be a valid mail address.
proxy_mailto:
# /etc/nginx/sites-available/artemis.conf
# Uncomment to change load balancing method from default (which is round robin)
# Can be "least_conn" or "ip_hash"
# proxy_load_balancing_method: ip_hash

proxy_resolver: "127.0.0.53 valid=300s"

proxy_worker_rlmmiit_nofile: 30000
proxy_worker_connections: 20000
proxy_server_names_hash_bucket_size: 256

proxy_generate_dh_param: true

proxy_send_timeout: "900s"
proxy_read_timeout: "900s"
fastcgi_send_timeout: "900s"
fastcgi_read_timeout: "900s"

# Restrict Artemis to clients from these ranges; empty serves everyone.
proxy_allowed_ranges: []
#   - "172.24.152.0/24"
#   - "2a09:80c0:ac18:9800::/64"
```

## Example Usage

Here is an example playbook:

```yaml
- hosts: proxy
  roles:
    - role: ls1intum.proxy
      vars:
        servers:
          - name: "example.com"
            ssl_certificate_path: "/etc/ssl/certs/example.com.crt"
            ssl_certificate_key_path: "/etc/ssl/private/example.com.key"
            default_server: true
        redirects:
          - name: "redirect.example.com"
            ssl_certificate_path: "/etc/ssl/certs/redirect.example.com.crt"
            ssl_certificate_key_path: "/etc/ssl/private/redirect.example.com.key"
            default_server: false
            to: "https://example.com"
        proxy_available_nodes:
          - hostname: "node1.example.com"
          - hostname: "node2.example.com"
        proxy_target_port: 8080
        proxy_forward_ssh: true
        proxy_node_protocol: http
        proxy_mailto: "admin@example.com"
        proxy_resolver: "127.0.0.53 valid=300s"
        proxy_worker_rlmmiit_nofile: 30000
        proxy_worker_connections: 20000
        proxy_server_names_hash_bucket_size: 256
        proxy_generate_dh_param: true
        proxy_send_timeout: "900s"
        proxy_read_timeout: "900s"
        fastcgi_send_timeout: "900s"
        fastcgi_read_timeout: "900s"
```

## Prefer hybrid TLS key exchange

On nginx linked with OpenSSL 3.5 or newer, set the following group list in the proxy inventory to prefer the hybrid
groups of RFC 10024 for TLS 1.3 connections:

```yaml
proxy_tls_groups: "X25519MLKEM768:SecP384r1MLKEM1024:SecP256r1MLKEM768/secp384r1"
```

The slash gives the hybrid groups higher priority. A client that advertises one of them but sends only a classical key
share initially will receive a HelloRetryRequest, adding one round trip. Clients without a hybrid group fall back to
`secp384r1`, the default of this role. The list deliberately offers no other classical group, so a client that
supports neither a hybrid group nor P-384 cannot connect, exactly as with the default. The group list can be used with
either RSA or ECDSA certificates.
Check the OpenSSL version used by nginx with `nginx -V` before selecting this profile.
See the [OpenSSL group selection rules](https://docs.openssl.org/3.5/man3/SSL_CTX_set1_curves/).

## Tightening TLS 1.2

Hybrid key exchange only exists in TLS 1.3. Clients that still use TLS 1.2 keep working with the defaults. To offer them
AES-256 with GCM only, set:

```yaml
proxy_tls_ciphers: "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384"
```

The two entries make the list work with ECDSA and with RSA certificates. The list does not affect the cipher suites
of TLS 1.3. To turn TLS 1.2 off, set `proxy_tls_protocols: "TLSv1.3"`. Log the TLS version first (see below) to learn
which clients would be locked out.

## Restricting TLS 1.3 cipher suites and signature algorithms

`proxy_tls_ciphers` only covers TLS 1.2. nginx has no directive of its own for the cipher suites of TLS 1.3 or for
signature algorithms, so the role passes both to OpenSSL with `ssl_conf_command` when the variables are set. The
following profile offers only algorithms that BSI TR-02102-2 (version 2026-01) or the NSA CNSA suite recommend:

```yaml
proxy_tls_ciphers: "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384"
proxy_tls13_ciphersuites: "TLS_AES_256_GCM_SHA384"
proxy_tls_signature_algorithms: "rsa_pss_rsae_sha384:rsa_pss_rsae_sha256:rsa_pss_rsae_sha512:rsa_pss_pss_sha384:rsa_pss_pss_sha256:rsa_pss_pss_sha512:ecdsa_secp384r1_sha384:ecdsa_secp256r1_sha256:ecdsa_secp521r1_sha512:rsa_pkcs1_sha384"
```

With an RSA certificate, keep `rsa_pkcs1_sha384` in the list. Some TLS 1.2 clients offer only PKCS #1 v1.5
signatures, among them the scanner of SSL Labs, which otherwise reports that the server has no TLS 1.2 and grades it F.
RFC 9151 requires this algorithm for TLS 1.2; BSI recommended it only until 2025. It is never used in TLS 1.3.

The group and signature algorithm names depend on the OpenSSL version nginx is linked with. nginx refuses to start
with a name its OpenSSL does not know, so check `nginx -V` and run `nginx -t` on the host before rolling out a list.

## Logging the TLS version and key exchange group

With `proxy_log_tls_details: true` the role appends `$ssl_protocol $ssl_cipher $ssl_curve` to the `main` access log
format in `nginx.conf`. A request then ends with, for example, `TLSv1.3 TLS_AES_256_GCM_SHA384 X25519MLKEM768`, and a
request over plain HTTP ends with `- - -`. The fields are added at the end of the line, so tools that read the leading
fields keep working. The role only changes the log format that ships with the nginx.org package and leaves a format
that you customised as it is.

## HTTP/3 after a reload

When nginx reloads its configuration, which a certificate renewal also triggers, the previous worker processes keep
running until their open connections are closed. With long-lived connections such as WebSockets this can take hours.
During that time the old and the new workers read from the same QUIC sockets, so a new HTTP/3 connection fails whenever
an old worker picks up its packets. Browsers then fall back to HTTP/2, so nothing breaks, but the share of HTTP/3
requests stays low until the old workers are gone.

`proxy_worker_shutdown_timeout` limits how long the old workers may stay:

```yaml
proxy_worker_shutdown_timeout: "1h"
```

When the time is up, nginx closes the remaining connections of the old workers. WebSocket clients reconnect, but an
upload or download that is still running on an old worker is cut off, so choose a value above your longest transfers.
The `quic_bpf` directive of nginx does not help here: it routes the packets of existing connections, and in a test
new connections failed as often with it as without it.

## Blocking a network

`proxy_blocked_ranges` shuts out a network that is attacking the instance (e.g. credential stuffing or a flood).
Requests from the listed ranges are answered with nginx's `444`, which closes the connection without a response.

```yaml
proxy_blocked_ranges:
  - "198.51.100.0/24"
  - "2001:db8::/32"
```

`proxy_blocked_users` does the same for the user name in a request's Basic `Authorization` header, which nginx parses
even though the proxy never asks for credentials. This keeps blocking traffic for a retired account after it moves to
a new address.

```yaml
proxy_blocked_users:
  - "retired_service_account"
```

A few things worth knowing:

- **The check runs before the restricted access mode** and is independent of it: a range stays blocked even if it is
  also listed in `proxy_allowed_ranges`.
- **It covers every server block**, including the plain HTTP redirect and the redirect-only hostnames.
- **Git over SSH is blocked too** for `proxy_blocked_ranges`. `proxy_blocked_users` has no effect there.
- **The match is on the real TCP peer, not `X-Forwarded-For`** - see the note under restricted access mode below.

## Restricting access to an IP range

Setting `proxy_allowed_ranges` puts the proxy into restricted access mode: only clients whose address falls into one
of the listed ranges reach the Artemis nodes, and every other request is answered with the maintenance page that this
role already serves for a failed upstream. Leaving the list empty - the default - serves everyone and changes nothing.

```yaml
proxy_allowed_ranges:
  - "172.24.152.0/24"            # VPN pool
  - "2a09:80c0:ac18:9800::/64"   # VPN pool (IPv6)
  - "131.159.0.0/16"             # campus network
```

Useful to keep an instance up but out of reach while an exam is being prepared, or to hold students out during a
migration without taking the deployment down. Flip it back to `[]` and re-run the role to open the instance again.

A few things worth knowing:

- **List both address families.** The check matches the address nginx actually sees. A dual-stack client that happens
  to prefer IPv6 is locked out when only the IPv4 range is listed, which looks like an intermittent failure rather
  than a configuration mistake.
- **Blocked requests are answered `503`**, with the same page as an upstream outage. That is deliberate: it reads as
  "unavailable right now" rather than "forbidden", and search engines will not index it.
- **Git over SSH is restricted too.** Port 7921 is limited to the same ranges, otherwise clones, pushes and fetches
  would continue to work for everyone while the web interface was closed. There is no maintenance page for a raw TCP
  connection, so an SSH client outside the ranges just has its connection closed.
- **Do not forget the build agents.** They clone through `version_control.localvc.url` / `ssh_url`, which normally
  points at this proxy, so an agent outside the listed ranges gets the maintenance page instead of the repository
  and its builds fail. Include their addresses, or point them at the nodes directly.
- **The match is on the real TCP peer, not `X-Forwarded-For`.** A client cannot talk its way in with a header, but
  the restriction also stops working as intended if another proxy or CDN sits in front of this one - every request
  would then carry that proxy's address.
- The redirect-only server blocks from `redirects` are not restricted; they send the client to the main hostname,
  where the restriction applies.

## SSH behind a load balancer

`proxy_forward_ssh` forwards port 7921 at the TCP level, which hides the client from the Artemis nodes: every SSH
connection appears to come from this proxy. That means git SSH rate limiting shares a single bucket across all users,
the VCS access log records the proxy rather than the person, and Artemis cannot tell which address a build agent
connects from.

Setting `proxy_ssh_proxy_protocol: true` makes nginx prepend a HAProxy PROXY protocol header naming the real client.
The Artemis nodes only believe that header from addresses they are told to expect it from, so both sides have to be
configured:

```yaml
# on the proxy
proxy_ssh_proxy_protocol: true

# on the Artemis nodes
version_control:
  localvc:
    ssh_proxy_protocol_trusted_sources:
      - "10.0.0.1"  # the address of the proxy above
```

An Artemis node refuses an SSH connection that arrives from a listed address without a valid header, and treats a
connection from any other address as ordinary SSH. Connections that bypass the proxy are therefore unaffected.

A PROXY protocol header carries no signature and no shared secret, so nothing about the header itself proves it is
genuine. What makes it trustworthy is only which source addresses may send one, and a TCP source address cannot be
forged without being on the network path. The consequence is that anything able to connect from a listed address can
name any client address it likes: list the proxy's single address rather than a whole subnet, and restrict port 7921 at
the firewall so that only the proxy can reach it.

> [!WARNING]
> Enable both halves in the same deployment. `proxy_ssh_proxy_protocol: true` without
> `ssh_proxy_protocol_trusted_sources` breaks every SSH connection through this proxy, and the reverse refuses them on
> the node. Requires an Artemis version whose SSH listener supports the PROXY protocol.
