# Artemis

This role installs Artemis on a host. The role supports single node installations as well as multi node installations.

## Role Variables and Configuration

Default variables can be found in the `defaults/main.yml` file.

### `artemis_version`

The deployed Artemis version. Accepted values:

- A [GitHub release tag](https://github.com/ls1intum/Artemis/releases) — either 3-segment (`9.1.2`) or 2-segment (`9.2`). The role downloads the WAR selected by `artemis_war_variant` from the GitHub release.
- An absolute path to a local `Artemis.war` (e.g. `/home/user/Artemis.war`). The role rsyncs it onto the target host.
- An absolute path to a local directory of WARs (e.g. a CI artifact). The role rsyncs the file selected by `artemis_war_variant` from it.
- For Docker-based deployments (`use_docker: true`), the same string is used as the `ghcr.io/ls1intum/artemis:<tag>` image tag.

> **YAML quoting:** when recording a 2-segment version in YAML (`group_vars`, `host_vars`, JSON/YAML extra-vars), always quote it: `artemis_version: "9.2"`. Without quotes YAML parses `9.2` as a float, and values like `9.10` silently become `9.1`. The role asserts the value is a string at entry time and fails fast otherwise.

### `artemis_war_variant`

The executable a systemd node runs:

| Value | WAR |
|---|---|
| `universal` (default) | `Artemis.war` |
| `core` | `Artemis-core.war` |
| `buildagent` | `Artemis-buildagent.war` |
| `aiworker` | `Artemis-aiworker.war` (Artemis 10.9 and later) |
| `auto` | `aiworker` on an [AI worker node](#ai-worker-nodes), otherwise `core` or `buildagent` from `continuous_integration.localci.is_core_node` / `is_build_agent`, `universal` for a node with both |

Only releases that publish the role-specific WARs support `core`, `buildagent`, `aiworker` and `auto`. Set `auto` in the inventory
to deploy them, and `universal` to roll back to an older release.

The role takes the SHA-256 digest of the selected WAR from the `SHA256SUMS` manifest of the release, or from `SHA256SUMS`
in the local directory or next to the local WAR. A role-specific WAR without a manifest entry fails before any service
stops. The universal WAR is checked when the manifest lists it and installed unchecked otherwise, as for older releases.
Supply `artemis_war_checksum` as `sha256:<64 hex digits>` to set the digest yourself. A custom `artemis_war_url` needs its
own `artemis_war_checksum` to be verified, because the role reads the manifest only for the default URL.
The role verifies the staged WAR on the target before stopping services. Run cluster upgrades in one play batch
using the default linear strategy so every node can finish staging and backup before shutdown.
After restarting node 1, the role waits for HTTP 200 from `http://127.0.0.1:<artemis_server_port>/management/health/readiness`
on that host. Release tags before 9.3 use `/management/info` because those releases require authentication for readiness.
For a local universal WAR of unknown version, the inventory wrapper selects `/management/info` when
`artemis_universal_rollback` is enabled. For other local WARs from before 9.3, set `artemis_primary_health_url`
to the primary’s direct `/management/info` URL.
Set `artemis_primary_health_url` to the primary’s direct readiness URL when using HTTPS, a separate management port or a custom context path. If this check or the primary restart fails, the other nodes stay stopped for recovery.
Retrying the same WAR preserves the previous executable in `artemis.war.old`.

### `artemis_release_version`

Optional. The Artemis release that is deployed, used only to validate version-dependent settings. The role derives it from
the release tag in `artemis_version`, or from the Docker tag `artemis_build_version` on Docker hosts. A local WAR path or a
branch tag carries no release, so the role then assumes Artemis 10.9 or later. Set `artemis_release_version: "10.8"` to
deploy Artemis 10.8 from such a source with `api: chat-completions` presets. Artemis 10.9 removed `chat-completions`, so the
role rejects it on 10.9 and later; use `api: responses` for chat models.

### Variables that have to be configured for a single node installation:

```
artemis_server_url: "https://artemis.example.com"
artemis_database_password: "your_database_password"

artemis_internal_admin_password: "your_admin_password"

proxy_ssl_certificate_path: "/path/to/ssl_certificate"
proxy_ssl_certificate_key_path: "/path/to/ssl_certificate_key"

artemis_jhipster_jwt: "your_jwt_secret"

artemis_operator_name: "<organization operating Artemis>"
artemis_operator_admin_name: "<name of its administrator>"
artemis_university_name: "<university or institution>"
```

The JWT secret can be generated with: `openssl rand -base64 64 | tr -d '\n'`.

The three installation metadata variables are required on core nodes; build agents do not receive them. Artemis
refuses to start a core node without meaningful values, even with telemetry disabled, and rejects template values such as
`Admin`, `Your University` or the angle-bracket examples above. `artemis_operator_name` is the organization operating Artemis,
`artemis_operator_admin_name` its administrator, and `artemis_university_name` the university or institution using
it. All three are shown on the About page; `artemis_send_admin_details: false` keeps the administrator's name and the
contact address out of telemetry, not off the About page.

### Additional Variables for external systems

To configure LDAP access for Artemis, add the following variables:
```
ldap:
  url: "ldaps://iauth.tum.de:636"
  user_dn: "cn=TUINI01-Artemis,ou=bindDNs,ou=iauth,dc=tum,dc=de"
  base: "ou=users,ou=data,ou=prod,ou=iauth,dc=tum,dc=de"
  password: "your_ldap_password"
```

OIDC login configuration (e.g. TUM Login, an alternative to LDAP):
```
artemis_oidc:
  enabled: true
  button_label: "TUM Login"
  client_id: "your_client_id"
  client_secret: "your_client_secret"
  issuer_uri: "https://login.example.com"
```
You can provide `authorization_uri`, `token_uri`, `user_info_uri`, and `jwk_set_uri` individually. Claim mappings default to standard OIDC claims and can be overridden via `mappings.*`.

On Artemis versions with configurable OIDC ID token verification, set `artemis_oidc.id_token_signature_algorithm` to
`ES256` when the identity provider signs this client’s ID tokens with a P-256 key. Coordinate the setting with the
client registration at the provider. Omitting it uses the Artemis default of `RS256`.

Artemis requests the scopes `openid`, `profile` and `email` by default. Set `scopes` to request more, for example the client-specific scope of TUM Login that releases the matriculation number, and map the claim of the same name:
```
artemis_oidc:
  scopes: ["openid", "profile", "email", "imMatrikelNr"]
  mappings:
    matriculation_number: "imMatrikelNr"
```
The scopes are rendered as one comma-separated value. The identity provider has to know the scope for your client; TUM Login registers client-specific scopes on request.

To allow internal user registration:
```
user_management:
  registration:
    allowed_email_pattern:  ([a-zA-Z0-9_\-\.\+]+)@((tum\.de)|(in\.tum\.de)|(mytum\.de))
    allowed_email_pattern_readable: '@tum.de, @in.tum.de, @mytum.de'
    cleanup_time_minutes: 2
```

LocalVC configuration:
```
localvc:
  url: "https://artemis.example.com"
  repo_storage_base_path: "/path/to/repo_storage"
  ssh_key_path: "/opt/artemis/ssh-keys" # Key path for the SSH host keys
  build_agent_use_ssh: true # Setting whether SSH should be used.
  ssh_url: "ssh://git@artemis.example.com:7921/" # URL template for SSH clone operations.
  # Proxies that forward port 7921 at the TCP level and announce the real client with a PROXY protocol header.
  # Only set this together with proxy_ssh_proxy_protocol on those proxies; enabling one half breaks SSH.
  ssh_proxy_protocol_trusted_sources:
    - "10.0.0.1"
```

**Build agent authentication.** Pick the first that applies; neither of the first two needs a secret from you,
because the agents establish their own credentials:

1. **SSH keys (recommended).** Set `build_agent_use_ssh: true` and `ssh_url`. Each agent generates its own key pair
   at startup and publishes only the public half, so there is nothing to distribute, rotate or keep in sync.
2. **Build job clone tokens.** Used automatically over HTTPS when `build_agent_use_ssh` is `false`. This needs no
   configuration at all: every build job carries a credential scoped to its own repositories.
3. **`build_agent_git_credentials`.** A shared username and password, accepted **only on a local VC node that does
   not run local CI** — in practice [Jenkins with LocalVC](https://docs.artemis.tum.de/admin/jenkins-localvc).
   A node running local CI refuses to start with it, and this role fails the play before the deploy reaches that
   point.

```
localvc:
  # Jenkins with LocalVC only. Do not set this where continuous_integration.localci is configured.
  build_agent_git_credentials:
    user: "build_agent_user"
    password: "build_agent_password"
```

LocalCI configuration:
```
continuous_integration:
  localci:
    is_core_node: true
    is_build_agent: true
    concurrent_build_size: 2
    proxy:
      http_proxy: "http://proxy:8080"
      https_proxy: "http://proxy:8080"
      no_proxy: "localhost"
    image_cleanup:
      expiry_days: 3
      schedule_time: "0 0 4 * * *"
    # Optional. Bounds which hosts may act as a build agent, and which reverse proxies may be believed when
    # resolving the client of a git request. An empty allowed_ranges means no restriction.
    build_agent_network:
      allowed_ranges: [] # e.g. ["10.0.0.0/8"]
      trusted_proxies: [] # e.g. ["10.0.0.1"]
```

Jenkins configuration:
```
continuous_integration:
  jenkins:
    url: "https://jenkins.example.com"
    user: "jenkins_user"
    password: "jenkins_password"
    vcs_credentials: "jenkins_vcs_credentials"
    artemis_auth_token_key: "jenkins_artemis_auth_token_key"
    artemis_auth_token_value: "jenkins_artemis_auth_token_value"
```

Hades configuration (uses an instance of [hades](https://github.com/ls1intum/hades) and [hades-artemis-adapter](https://github.com/ls1intum/hades-artemis-adapter)):
```
continuous_integration:
  hades:
    url: "https://hades.example.com"
    artemis_auth_token_value: "hades_artemis_auth_token_value"
    auth_key: "key_used_to_authenticate_artemis_to_hades"
    adapter_endpoint: "https://hades-artemis-adapter.example.com/adapter/test-results"
```

Athena configuration:
```
athena:
  url: "https://athena.example.com"
  secret: "athena_secret"
```

To set the **Atlas Agent** toggle whenever a core node starts, configure `atlas.agent.enabled_on_startup` on every
core node. Both native and Docker deployments accept `true` and `false`. Administrators can still change the
toggle at runtime. If you omit the setting, Artemis keeps its stored value and defaults to off in an empty store.

```yaml
atlas:
  enabled: true
  atlasllm:
    enabled: true
  agent:
    enabled_on_startup: true
```

The agent also needs configured LLM presets. Automatic updates require a course opt-in and a scheduling node.
See the [Atlas Agent setup guide](https://docs.artemis.tum.de/admin/artemis-intelligence#enable-the-atlas-agent).

LLM configuration:

Artemis reads all language model settings from one catalog under `artemis.llm` (endpoints and presets) and from preset
assignments in each module, see the [Artemis documentation](https://docs.artemis.tum.de/admin/llm-configuration). Define the
catalog in `artemis_llm` with Artemis' own key names, and the assignments in `artemis_llm_assignments` as keys below `artemis`.
Hyperion itself is switched on with `artemis_hyperion_enabled: true`:

```yaml
artemis_llm:
  endpoints:
    logos:
      base-url: https://logos.example.org/v1
      api-key: "{{ vault_logos_api_key }}"
  presets:
    large: { endpoint: logos, model: gpt-6.1-terra, api: responses, reasoning-effort: medium }
    embed: { endpoint: logos, model: Qwen/Qwen3-Embedding-8B, api: embeddings }

artemis_llm_assignments:
  hyperion.llm-presets.default: large
  weaviate.embedding-llm-preset: embed

artemis_hyperion_enabled: true
```

Both are rendered into `application-prod.yml` and `artemis.env` (environment variable names without dashes, list entries by
index). Names of endpoints and presets use only lowercase letters and digits. This needs Artemis 10.8 or later. The variables
of older versions (`spring_ai`, `artemis_llm_cost`, `deimos.llm`, the Metis `base_url`, `api_key` and `model` below `metis.llm`, and the Weaviate `open_ai_embedding_model`, `open_ai_base_url`
and `gpu_api_key`) are no longer rendered, and the role stops if one of them is still set. On Docker hosts the role also stops
if an endpoint sets `custom-headers`, because environment variable names cannot carry the exact header names.

Course Home AI welcomes are off by default. To enable them on core nodes with an Artemis release that supports mode-specific presets, set:

```yaml
artemis_course_home_ai_enabled: true
artemis_llm_assignments:
  course-home.ai.local-llm-preset: welcomelocal
  course-home.ai.cloud-llm-preset: welcomecloud
```

Define at least one assigned chat preset in `artemis_llm.presets`. Use approved local inference for the local preset and
external inference for the cloud preset. Students receive a template welcome if their chosen mode lacks a preset. See the
[Course Home AI documentation](https://docs.artemis.tum.de/admin/course-home-ai/).

Set `artemis_hyperion_quiz_pool_enabled_on_startup` to `true` or `false` in the inventory to apply that value
whenever a core node starts. Administrators can change the Smart Quizzes toggle at runtime. If you omit the
variable, Artemis uses the value retained in Redis or Valkey. It starts off when the store has no value,
including after a restart with the in-memory Local provider.

Iris configuration:
```
iris:
  url: "https://iris.example.com"
  secret: "iris_secret"
```

Mail configuration:
```
mail:
  host: "smtp.example.com"
  port: 587
  user: "smtp_user"
  password: "smtp_password"
  protocol: "smtp"
  ssl_trust: "smtp.example.com"
  smtp_auth: true
  smtp_ssl_enable: false
  smtp_starttls_enable: true
```

- `artemis_notification_email` overrides the sender address of notification emails. Defaults to `<local-part>+notification@<domain>` derived from `artemis_email` (subaddressing); set it explicitly if your mail server does not support subaddressing.

LTI configuration:
```
lti:
  oauth_secret: "lti_oauth_secret"
  trust_external_lti_systems: true
```

**Security note:** While `lti.trust_external_lti_systems` defaults to `false`, it should only be set to `true` if you are sure to trust LTI consumers to use Artemis as an LTI provider and allow users to authenticate to Artemis from within the LTI consumer; otherwise, this might lead to unsafe configurations.

### Exercise sharing

Omitting the `sharing` block leaves exercise sharing off by default. An existing block with
`url`, `apikey`, and `actionname` enables sharing. You can also set `enabled: true` explicitly.

```yaml
sharing:
  enabled: true
  url: "https://exchange.example.org"
  apikey: "{{ vault_sharing_api_key }}"
  actionname: "Export to Artemis"
```

Set `sharing.enabled` to `false` to disable sharing. The role writes only the disabled flag
to the native and Docker configurations, even when the inventory still contains connection details.

```yaml
sharing:
  enabled: false
```

### Additional Variables for multi node installations

For native deployments, set `artemis_repo_basepath` to the same shared filesystem on every core node. Artemis reads and
writes both log stores directly there: `build-logs` contains downloadable build logs, and `failed-build-logs` contains the
failed-result logs shown in the build output panel.

For existing installations, copy each core's local `failed-build-logs` directory (under `artemis_working_directory`) into
the shared directory, preserving the exercise/submission/result hierarchy and file timestamps. Coordinate a final copy
with each core's restart to capture late writes. Verify the shared copies before deleting the old local files.
The role configures the storage path; operators perform the file migration.

Valkey configuration (required for multi-node setups):
```
valkey:
  host: "your_valkey_wireguard_address" # Unbracketed WireGuard address of the host running the valkey role
  port: 6379
  username: "artemis"
  password: "your_valkey_password"
```

Redis carries all cross-node state of a cluster. The JHipster registry, and with it Hazelcast clustering through
Eureka discovery, has been removed, so a multi-node install without `valkey` fails the variable checks.
`registry`, `artemis_jhipster_registry_password`, `hazelcast_address`, `artemis_eureka_instance_id` and `sentry`
are no longer read and can be dropped from your inventory. Each node's name is now its `artemis_valkey_client_name`.

Active MQ configuration:
```
broker:
  url: "fcfe:0:0:0:0:0:b:1" # Default address in the wireguard network
  username: "brokeruser"
  password: "your_broker_password"
```

## Example Usage

Please refer to https://github.com/ls1intum/artemis-ansible for concrete examples.

## AI worker nodes

An AI worker node runs Hyperion's whole-exercise generation: the `aiworker` profile of Artemis, which drafts an exercise
with the configured LLM and verifies it in Docker sandboxes. Like a build agent it is a systemd node of this role, runs
the same Artemis release as core and is staged, stopped and restarted with the other nodes in one rollout. It has no
database and no HTTP server and reaches core only through `valkey`. See the Artemis
[AI Worker documentation](https://docs.artemis.tum.de/admin/aiworker) for its operation.

Give the worker a host or VM of its own with Docker installed. It controls that Docker daemon and runs generated code
there, so never put it on a host with a core node, a build agent or a database.

```yaml
artemis_is_aiworker: true
artemis_aiworker_id: worker-1
artemis_war_variant: auto          # Artemis-aiworker.war, published from Artemis 10.9 on
artemis_aiworker_slots: 1          # concurrent generations, 1 to 16
valkey: { host: ..., port: 6379, username: ..., password: ... }  # the same store as core
artemis_llm: ...                   # the same catalog as core
```

The worker renders its own small `application-prod.yml` with the `valkey` connection, the `artemis_llm` catalog and the
`artemis.aiworker` settings, and starts with `prod,aiworker`. Core sends the preset of a run by name, so the worker
needs the catalog of core; presets used for generation need `max-retries: 0`. The JVM gets
`artemis_aiworker_heap_mb` (2 GB); leave the rest of the host to the sandboxes, `artemis_aiworker_slots` times
`artemis_aiworker_sandbox_memory_bytes`. `artemis_aiworker_sandbox_image` overrides the sandbox image Artemis ships,
`artemis_aiworker_runtime`, `artemis_aiworker_sandbox_cpu_quota` and `artemis_aiworker_sandbox_pids` its limits.
Docker installs (`use_docker`) are not supported for worker nodes.

On the core nodes:

- Set `artemis_hyperion_exercise_generation_enabled: true` on every exercise-writing node.
- A core node with `artemis_hyperion_enabled`, LocalCI and LocalVC then coordinates the workers. Set
  `artemis_aiworker_ids` to the `artemis_aiworker_id` of every worker of the installation there.
- Set `artemis_aiworker_enabled: true` only to coordinate workers for another workload than Hyperion generation.

Generation needs a durable `valkey`: `valkey_appendonly: true`, `valkey_appendfsync: always` and
`valkey_maxmemory_policy: noeviction`, which the role checks. The role does not drain generation
runs: stop new generations and let running ones finish before a rollout.
