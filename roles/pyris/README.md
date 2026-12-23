# Pyris

This role installs Pyris on a host. The role supports single node installations via Docker.

## Standalone releases

By default the role continues to use the original `docker/pyris-production.yml` from `pyris_branch`.
For a standalone release, first install a reviewed checkout on the host outside the directory replaced by
the legacy wrapper. Set `pyris_standalone_compose_file` to the absolute path of its production file
under `compose/`. Use the external Weaviate profile if your database is managed separately.

Do not pass a standalone `pyris-*` tag to the legacy wrapper. Its entry point only works with legacy images.
Enable test deployment only after installing the standalone helper and a profile that selects the new image path.

**Back up and verify Weaviate first.** Legacy Pyris bundled Weaviate 1.25.3. The imported profile uses
1.37.9. Never mount the older database directly in the newer container. Restore a backup into a separate
directory and follow the [upgrade guide](https://docs.weaviate.io/deploy/migration) one minor version at
a time. Check the restored data and keep the original snapshot for rollback. A separately managed database
stays on its own host.

Before switching, record the old project name and absolute paths. Set `pyris_standalone_project_name`,
`pyris_transcription_data_directory` and, for the bundled service, `pyris_weaviate_directory` to the verified compatible data paths. Pin
`pyris_build_version` to a published standalone tag from the [Pyris matrix](https://github.com/ls1intum/Pyris#artemis-compatibility).
The standalone helper accepts only the new Pyris image path. Keep the legacy setup until both that
image and the matching Compose file are available. The helper uses the administrator's Compose file
even for test images. It never checks out a pull request on the server.

## Configuration

To configure the role, you need to set the required variables in your Ansible playbook or inventory. The following variables are required:

- `pyris_deployment_user_public_key`: The public key for the deployment user.
- `pyris_general_config`: The content of `application.yml`.
- `pyris_llm_config`: The content of `llm_config.yml`, a list of models.
- `proxy_ssl_certificate_path`: The path to the SSL certificate for the proxy.
- `proxy_ssl_certificate_key_path`: The path to the SSL certificate key for the proxy.
- `pyris_branch`: The branch that holds the Compose files. Only for the legacy layout, without `pyris_standalone_compose_file`.

Default variables can be found in the `defaults/main.yml` file.

### Variables that have to be configured for a single node installation:

```
pyris_deployment_user_public_key: "your_public_key"

pyris_general_config: {} # content of application.yml
pyris_llm_config: [] # content of llm_config.yml

proxy_ssl_certificate_path: "/path/to/ssl_certificate"
proxy_ssl_certificate_key_path: "/path/to/ssl_certificate_key"
```

See [application.example.yml](https://github.com/ls1intum/Pyris/blob/main/application.example.yml) and
[llm_config.example.yml](https://github.com/ls1intum/Pyris/blob/main/llm_config.example.yml) for the available options. Take
API keys from a secret store, for example with the `hashi_vault` lookup.

### Changing the configuration only

`--tags pyris_config` writes `application.yml` and `llm_config.yml` and restarts the application container if one of them
changed. The deployed image and Nginx stay as they are.

### Repeating a failed restart

The role restarts Pyris only after a change. If a restart fails, for example because the image is not published yet, the next
run does not repeat it. Run `./pyris-docker.sh restart <tag>` in the working directory on the host, in the legacy layout with
the branch as second argument. If the configuration changed too, also run `docker restart pyris-app`.

## Example Usage

Here is an example playbook for a single node installation:

```yaml
- hosts: pyris
  roles:
    - role: ls1intum.artemis.pyris
      vars:
        pyris_deployment_user_public_key: "your_public_key"
        pyris_general_config: "{{ your_application_config }}"
        pyris_llm_config: "{{ your_llm_config }}"
        proxy_ssl_certificate_path: "/path/to/ssl_certificate"
        proxy_ssl_certificate_key_path: "/path/to/ssl_certificate_key"
```
