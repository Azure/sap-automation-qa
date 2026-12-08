# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

"""
Test class for ASCS node crash tasks.

This test class uses pytest to run functional tests on the ASCS nocde crash tasks
defined in roles/ha_scs/tasks/ascs-node-crash.yml. It sets up a temporary test environment,
mocks necessary Python modules and commands, and verifies the execution of the tasks.
"""

import os
import shutil
import sys
from pathlib import Path
import ansible_runner
import pytest
import yaml
from tests.roles.ha_scs.roles_testing_base_scs import RolesTestingBaseSCS


class TestASCSNodeCrash(RolesTestingBaseSCS):
    """
    Test class for ASCS node crash tasks.
    """

    @pytest.mark.parametrize("os_family", ["SUSE", "RedHat"])
    @pytest.mark.parametrize("ensa_version", [1, 2])
    def test_ensa_detection_selects_validation(
        self, tmp_path: Path, os_family: str, ensa_version: int
    ) -> None:
        """Run only the real ENSA probe and validation branches, never the crash tasks.

        :param tmp_path: Isolated Ansible project and executable directory.
        :param os_family: Supported target operating system family.
        :param ensa_version: ENSA version simulated by the process probe.
        """
        role_path = Path(__file__).parents[3] / "src/roles/ha_scs/tasks/ascs-node-crash.yml"
        role_tasks = yaml.safe_load(role_path.read_text(encoding="utf-8"))
        execution_tasks = next(task["block"] for task in role_tasks if "block" in task)
        probe = next(task for task in execution_tasks if task.get("register") == "ensa2_check")
        validation_block = next(
            task["block"]
            for task in execution_tasks
            if task.get("when") == "ansible_hostname == cluster_status_pre.ers_node"
        )
        validations = [
            task
            for task in validation_block
            if task.get("register")
            in ("cluster_status_test_execution_ensa1", "cluster_status_test_execution_ensa2")
        ]
        bin_path = tmp_path / "bin"
        bin_path.mkdir()
        pgrep = bin_path / "pgrep"
        pgrep.write_text(
            "#!/bin/sh\n" + ("printf '12345\\n'\nexit 0\n" if ensa_version == 2 else "exit 1\n"),
            encoding="utf-8",
        )
        pgrep.chmod(0o755)
        library = tmp_path / "project/library"
        library.mkdir(parents=True)
        (library / "get_cluster_status_scs.py").write_text(
            "from ansible.module_utils.basic import AnsibleModule\n"
            "module = AnsibleModule(argument_spec={'sap_sid': {'type': 'str'}})\n"
            "module.exit_json(changed=False, ascs_node='scs02', ers_node='scs01')\n",
            encoding="utf-8",
        )
        result = ansible_runner.run(
            private_data_dir=str(tmp_path),
            playbook=[
                {
                    "name": "Validate ENSA detection without crashing nodes",
                    "hosts": "localhost",
                    "gather_facts": False,
                    "environment": {"PATH": f"{bin_path}:{os.environ['PATH']}"},
                    "vars": {
                        "ansible_connection": "local",
                        "ansible_python_interpreter": sys.executable,
                        "ansible_os_family": os_family,
                        "item": {"name": "ENSA detection"},
                        "sap_sid": "TST",
                        "cluster_status_pre": {"ascs_node": "scs01", "ers_node": "scs02"},
                        "default_retries": 1,
                        "default_delay": 0,
                    },
                    "tasks": [probe, *validations],
                }
            ],
            quiet=True,
        )
        assert result.rc == 0, result.stdout.read()
        assert not result.stats.get("failures")
        successful = {
            event["event_data"]["task"]: event["event_data"]["res"]
            for event in result.events
            if event["event"] == "runner_on_ok"
        }
        probe_result = next(
            output for name, output in successful.items() if "Check for ENSA version" in name
        )
        assert probe_result["rc"] == (0 if ensa_version == 2 else 1)
        assert probe_result["stdout"] == ("12345" if ensa_version == 2 else "")
        assert probe_result["invocation"]["module_args"]["_uses_shell"] is False
        executed_validations = [
            (name, output)
            for name, output in successful.items()
            if "Validate SCS cluster status" in name
        ]
        assert len(executed_validations) == 1
        name, output = executed_validations[0]
        assert name.endswith(f"ENSA{ensa_version}")
        assert output["ascs_node"] == "scs02"
        assert output["ers_node"] == "scs01"

    @pytest.fixture
    def ascs_node_crash_tasks(self):
        """
        Load the ASCS node crash tasks from the YAML file.

        :return: Parsed YAML content of the tasks file.
        :rtype: dict
        """
        return self.file_operations(
            operation="read",
            file_path=Path(__file__).parent.parent.parent
            / "src/roles/ha_scs/tasks/ascs-node-crash.yml",
        )

    @pytest.fixture
    def test_environment(self, ansible_inventory):
        """
        Set up a temporary test environment for the ASCS node crash tasks.

        :param ansible_inventory: Path to the Ansible inventory file.
        :type ansible_inventory: str
        :yield temp_dir: Path to the temporary test environment.
        :ytype: str
        """
        os.environ["TASK_NAME"] = "ascs-node-crash"
        task_counter_file = "/tmp/get_cluster_status_counter_ascs-node-crash"
        if os.path.exists(task_counter_file):
            os.remove(task_counter_file)
        temp_dir = self.setup_test_environment(
            role_type="ha_scs",
            ansible_inventory=ansible_inventory,
            task_name="ascs-node-crash",
            task_description="Simulate ASCS node crash",
            module_names=[
                "project/library/get_cluster_status_scs",
                "project/library/log_parser",
                "project/library/send_telemetry_data",
                "bin/crm_resource",
                "bin/echo",
            ],
            extra_vars_override={
                "node_tier": "scs",
            },
        )

        yield temp_dir
        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_functional_ascs_node_crash_success(self, test_environment, ansible_inventory):
        """
        Test the ASCS node crash tasks using Ansible Runner.

        :param test_environment: Path to the temporary test environment.
        :type test_environment: str
        :param ansible_inventory: Path to the Ansible inventory file.
        :type ansible_inventory: str
        """
        result = self.run_ansible_playbook(
            test_environment=test_environment, inventory_file_name="inventory_scs.txt"
        )

        assert result.rc == 0, (
            f"Playbook failed with status: {result.rc}\n"
            f"STDOUT: {result.stdout.read() if result.stdout else 'No output'}\n"
            f"STDERR: {result.stderr.read() if result.stderr else 'No errors'}\n"
            f"Events: {[e.get('event') for e in result.events if 'event' in e]}"
        )

        ok_events = []
        for event in result.events:
            if event.get("event") == "runner_on_ok":
                ok_events.append(event)

        assert len(ok_events) > 0
        assert not result.stats.get(
            "failures"
        ), f"Unrescued failures detected: {result.stats.get('failures')}"

        node_crash_executed = False
        validate_executed = False
        cleanup_executed = False
        post_status = {}
        pre_status = {}

        for event in ok_events:
            task = event.get("event_data", {}).get("task")
            if task and "Echo B to /proc/sysrq-trigger" in task:
                node_crash_executed = True
            elif task and "Test Execution:" in task and "Validate SCS" in task:
                validate_executed = True
                post_status = event.get("event_data", {}).get("res")
            elif task and "Cleanup resources" in task:
                cleanup_executed = True
            elif task and "Pre Validation:" in task and "Validate SCS" in task:
                pre_status = event.get("event_data", {}).get("res")

        assert post_status.get("ascs_node") == pre_status.get("ers_node")
        assert post_status.get("ers_node") == pre_status.get("ascs_node")

        assert node_crash_executed, "ASCS node crash task was not executed"
        assert validate_executed, "SCS cluster status validation task was not executed"
        assert cleanup_executed, "Cleanup resources task was not executed"
