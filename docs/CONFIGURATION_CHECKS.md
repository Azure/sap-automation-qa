# SAP Configuration Checks

SAP Configuration Checks is an integral part of the SAP Testing Automation framework, providing comprehensive validation of SAP system configurations on Azure infrastructure. This module ensures that SAP Database and SAP Central Services deployments meet enterprise requirements for compliance before entering production. This tool is designed to identify misconfigurations, deviations from best practices, and potential issues that could impact system's stability and performance.

This tool is a new version of the existing [Quality Checks scripts](https://github.com/Azure/SAP-on-Azure-Scripts-and-Utilities/tree/main/QualityCheck), re-architected to provide a extensible, and maintainable solution. It leverages Python for core logic and Ansible for orchestration.

## Overview

Configuration validation serves as a critical quality gate in the SAP deployment lifecycle by:

- **Validating Azure Infrastructure**: Ensuring compute, storage, and network configurations align with SAP best practices
- **Verifying SAP Parameters**: Checking critical SAP HANA and application server settings
- **Assessing Cluster Health**: Validating Pacemaker configurations and resource constraints
- **Ensuring Compliance**: Confirming adherence to organizational and SAP security standards

## Configuration Check Categories

The configuration checks are organized into logical groups that can be executed independently or all at once. The main categories are:

1. **Infrastructure**
   - While not a separate execution category, infrastructure checks are performed as part of the other categories.
   - **Azure Compute**: VM SKU, Accelerated Networking, Availability Set/Zone, Proximity Placement Group.
   - **Storage**: Use of Premium SSD/Ultra Disk, Write Accelerator, disk caching policies, and redundancy settings.

2. **Database**
   - Validates SAP HANA or IBM DB2 specific settings.
   - **SAP HANA**: Checks memory allocation, system replication parameters, and Pacemaker cluster configurations (resource agents, fencing, constraints).
   - **IBM DB2**: Verifies hardware requirements, system language, and OS tuning parameters.

   HANA stripe-size checks distinguish confirmed single-disk storage from
   multi-disk or unknown layouts. See [SAP HANA stripe-size validation](#sap-hana-stripe-size-validation)
   for the skip conditions and direct-disk correlation behavior.

3. **Central Services**
   - Validates the configuration of ASCS (ABAP SAP Central Services) and ERS (Enqueue Replication Server) instances.
   - Checks for virtual hostname configuration, file system mount options, and service startup ordering.

4. **Application Servers**
   - Validates the configuration of the application server instances.

> [!NOTE]
>
> High Availability (HA) configuration checks and functional tests are currently supported only for SAP HANA databases. For IBM DB2 databases, only non-HA configuration checks are available.

## Pre-requisites

### 1. Setup Configuration

Follow the steps (1.1 - 1.5) in [Setup Guide for SAP Testing Automation Framework](./SETUP.MD) to set up the framework on a management server.

### 2. System Configuration

Update the `TEST_TYPE` parameter to `ConfigurationChecks` in [`vars.yaml`](./../vars.yaml). Unlike SAP functional runs, configuration checks do **not** require `SAP_FUNCTIONAL_TEST_TYPE`; the selector remains optional and is supplied only through `--extra-vars` when you want to limit scope.

Follow the steps (2.1 - 2.2) in [Setup Guide for SAP Testing Automation Framework](./SETUP.MD#2-system-configuration) to configure your system details.

### 3. Required Access and Permissions (required)

Effective configuration validation requires that the management server's managed identity (system or user assigned) has read permissions on all target Azure resources. This allows the framework to inspect the settings of services including, but not limited to, Azure Load Balancers, storage solutions (Managed Disks, Azure Files, Azure NetApp Files), and network infrastructure. Lacking the necessary access will prevent the configuration checks from identifying potential misconfigurations in the environment. For more details on configuring system assigned managed identity vs user assigned managed identity, see [Setup Guide for SAP Testing Automation Framework](./SETUP.MD#4-identity-and-authorization).

1. Depending on the type of managed identity method you want to use, configure managed identity on management server
   - [Configuring access using user-assigned managed identity](./SETUP.MD#option-1-user-assigned-managed-identity).
   - [Configuring access using system-assigned managed identity](./SETUP.MD#option-2-system-assigned-managed-identity).
2. Grant the managed identity (system- or user-assigned) the built-in **Reader** role on every resource group that contains SAP system components (VMs, managed disks, load balancers, virtual network, shared storage such as Azure NetApp Files or Azure Files). If everything resides in a single resource group, one assignment there is sufficient; if components are split across multiple resource groups, add a **Reader** role assignment on each resource group to allow the configuration checks to read and validate all infrastructure settings.

## Test Execution

You first need to make sure that you are logged into Azure CLI on the management server VM with the appropriate subscription context:

```bash
# Login to Azure using System Assigned Managed Identity
az login --identity

# Login to Azure using User Assigned Managed Identity
# When using management server with SLES or Ubuntu OS
az login --identity -client-id <client-id-of-user-assigned-managed-identity>
# When using management server with RHEL OS
az login --identity --username <client-id-of-user-assigned-managed-identity>

# Set the desired subscription context
az account set --subscription <subscription-id>
```

To execute the script, run the following commands:

```bash
# Help option
./scripts/sap_automation_qa.sh --help

# Run all configuration checks
./scripts/sap_automation_qa.sh

# Run all configuration checks with verbose logging
./scripts/sap_automation_qa.sh -vv

# Run only Database configuration checks (supports both HANA and DB2)
./scripts/sap_automation_qa.sh --extra-vars='{"configuration_test_type":"Database"}'

# Run only ASCS/ERS configuration checks
./scripts/sap_automation_qa.sh --extra-vars='{"configuration_test_type":"CentralServiceInstances"}'

# Run only Application Server configuration checks
./scripts/sap_automation_qa.sh --extra-vars='{"configuration_test_type":"ApplicationInstances"}'

# Run with verbose output and scoped to Database checks
./scripts/sap_automation_qa.sh --extra-vars configuration_test_type=Database -vv
```

### Supported `configuration_test_type` selectors

The supported selectors come from `src/vars/input-api.yaml` and are validated before playbook selection:

| Selector | Scope |
|----------|-------|
| `all` | Run every supported configuration-check family |
| `Database` | Database hosts, including HANA, Db2, and HA database validation when enabled |
| `CentralServiceInstances` | SCS and ERS hosts, including HA SCS validation when enabled |
| `ApplicationInstances` | Application server and PAS hosts |
| `WebDispatcherInstances` | Web dispatcher hosts plus the shared application-server execution path used by the current playbook |
| `ObserverInstances` | Reserved canonical selector in the catalog; the current playbook does not branch observer-only checks yet |

## SAP HANA stripe-size validation

The following checks retain their existing expected stripe sizes:

| Check | Mount point | Expected stripe size |
|-------|-------------|----------------------|
| `DB-HANA-0034` | `/hana/data` | `256.00k` |
| `DB-HANA-0036` | `/hana/log` | `64.00k` |

For these Azure-backed checks, striping is considered not applicable only in
the following cases:

| Storage layout | Collected stripe size | Result |
|----------------|-----------------------|--------|
| LVM volume group with exactly one physical volume | `0` (surrounding whitespace ignored) | `SKIPPED`: `Single-disk LVM; striping not applicable.` |
| Confirmed single direct disk without LVM, using a `/dev/sd*` or `/dev/nvme*` source | Empty or `0` (surrounding whitespace ignored) | `SKIPPED`: `Single direct disk; striping not applicable.` |
| Multi-disk storage or unknown disk count | Any value | Existing stripe-size validation remains active |
| Single disk with a nonzero stripe size | Any nonzero value | Existing stripe-size validation remains active |

An empty stripe size on LVM does not qualify for the single-physical-volume
exception. A skip is not a pass and does not change the expected stripe size.

### Direct-disk correlation

For non-LVM SCSI and NVMe device sources, the filesystem collector correlates
the Linux device name to a LUN using `device_lun_map`, resolving partition
sources to their parent devices using collected block-device metadata first.
It then resolves the LUN to an Azure disk name using instance metadata (IMDS).
A successful mapping records the Azure disk name and a disk count of one. This
enables HANA storage-type classification and disk-property collection even
when Azure resource names do not resemble Linux device names.

Without a matching device-to-LUN and IMDS entry, this mapping does not establish
a single-disk count, so it does not enable the direct-disk stripe-check exception.

The filesystem report also uses correlated disk names to look up disk count,
provisioned IOPS, and throughput. Its existing device-name suffix matching is
still active: an earlier suffix match can select an unrelated disk even when an
exact LUN-derived mapping exists. This report-matching limitation remains
unresolved; exact mappings need to take priority over suffix matching.

### Regression coverage

- [Filesystem collector tests](../tests/module_utils/filesystem_collector_test.py)
  cover SCSI and NVMe direct disks with and without LUN mappings, including
  storage classification, reported disk count, IOPS, and throughput.
- [Configuration-check tests](../tests/modules/configuration_check_module_test.py)
  cover both stripe-check IDs, single- and multi-disk layouts, unknown counts,
  whitespace around zero, empty direct-disk stripe sizes, and invalid nonzero
  stripe sizes.

## OS/DB support checks for custom images

`SAP-0002` validates the OS family against the supported database and VM role.
It normally uses the image publisher reported by Azure Instance Metadata Service (IMDS).
For custom or Azure Compute Gallery images with an empty publisher, it uses the guest OS
facts already gathered by Ansible instead. The report shows the resolved OS in Actual,
the allowed OS families in Expected, and the fallback source in Details.

Unsupported combinations still fail. Missing OS evidence or collection errors also fail;
an empty publisher alone does not make the check inapplicable. This check validates
OS-family compatibility, not OS-version support or certification of the custom image.

## SAP HANA Premium SSD v2 IOPS validation

`DB-HANA-0042` and `DB-HANA-0044` validate the aggregate provisioned IOPS of all Azure Premium SSD v2 disks backing `/hana/data` and `/hana/log`. For the documented VM SKUs listed below, STAF uses the SKU-specific requirement. For other Premium SSD v2 VMs below 8 TiB, it selects the required minimum from the VM's physical memory.

| Virtual machine memory or SKU | Data IOPS | Log IOPS |
|----------|----------:|----------:|
| Below 1 TiB | 3,000 | 3,000 |
| 1 TiB to below 2 TiB | 5,000 | 4,000 |
| 2 TiB to below 4 TiB | 12,000 | 4,000 |
| 4 TiB to below 8 TiB | 20,000 | 5,000 |
| M416ms_v2 | 25,000 | 5,000 |
| M624(d)s_12_v3 | 40,000 | 6,000 |
| M832(d)s_12_v3 | 40,000 | 6,000 |
| M832ixs | 40,000 | 9,000 |
| M832i(d)s_16_v3 | 60,000 | 10,000 |
| M832ixs_v2 | 60,000 | 10,000 |
| M896ixds_32_v3 | 80,000 | 10,000 |
| M1792ixds_32_v3 | 80,000 | 10,000 |

These thresholds follow [SAP HANA Azure virtual machine Premium SSD v2 configurations](https://learn.microsoft.com/en-us/azure/sap/workloads/hana-vm-premium-ssd-v2). The documented values are aggregate totals for each filesystem, not per-disk requirements. Other supported storage types retain the existing STAF minimums of 7,000 data IOPS and 2,000 log IOPS. If VM memory is unavailable or a Premium SSD v2 VM above 8 TiB does not match a documented SKU, STAF also retains those existing defaults.

## Viewing Test Results

After the test execution completes, a detailed HTML report is generated. The report provide the summary of each test cases that got executed for each VM.

**To locate and view your test report:**

1. **Navigate to your SAP system’s workspace directory:**

   Replace `<SYSTEM_CONFIG_NAME>` with the name of your SAP system configuration (for example, `DEV-WEEU-SAP01-X00`):

   ```bash
   cd WORKSPACES/SYSTEM/<SYSTEM_CONFIG_NAME>/quality_assurance/
   ```
  
2. **Find your report file:**

   The report file is named using the following format:

   ```html
   CONFIG_{SAP_SID}_{DB_TYPE}_{INVOCATION_ID}.html
   ```

   - `SAP_SID`: SAP system identifier from the workspace configuration.
   - `DB_TYPE`: Database platform such as HANA or DB2.
   - `INVOCATION_ID`: A unique identifier (Group invocation ID) for the test run which is logged at the end of test execution. Find example screenshot below:

   ![Test Execution Completion Screenshot](./images/execution_screenshot.png)

3. **View the report**

   You can open the HTML report in any web browser to review the results and logs.
