"""Local service manager used only by the systemd WAR rollout test."""

import os
from pathlib import Path

from ansible.module_utils.basic import AnsibleModule


def main():
    module = AnsibleModule(
        argument_spec={
            "name": {"type": "str", "required": True},
            "state": {"type": "str", "required": True},
        }
    )
    host = os.environ["WAR_FIXTURE_HOST"]
    state = module.params["state"]
    with Path(os.environ["WAR_FIXTURE_EVENTS"]).open("a") as events:
        events.write(f"{host} {state}\n")
    if (
        host == "primary"
        and state == "restarted"
        and os.environ["WAR_FIXTURE_FAIL_PRIMARY"] == "yes"
    ):
        module.fail_json(msg="simulated primary startup failure")
    module.exit_json(changed=True)


if __name__ == "__main__":
    main()
