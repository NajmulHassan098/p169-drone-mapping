# Phase 1 Brighton Beach Baseline

Status: **Not run.**

No real reconstruction result is claimed. The baseline stopped before NodeODM or the
Brighton Beach dataset could be started because this workstation cannot provide a
Docker Linux engine.

## Attempted setup

- Requested host ready check: completed.
- Docker CLI: version 29.10.2 is installed.
- Docker Desktop Linux engine: not running.
- Docker probe:

```text
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine;
check if the pipe or context exists
```

- WSL Linux distribution: none installed.
- WSL Ubuntu installation attempted:

```text
WSL2 is unable to start since virtualization is not enabled on this machine.
Please enable "Virtual Machine Platform" and virtualization in firmware.
Error code: Wsl/InstallDistro/Service/RegisterDistro/CreateVm/
HCS/HCS_E_HYPERV_NOT_INSTALLED
```

- CPU virtualization firmware status:
  - VM Monitor Mode Extensions: Yes
  - Second Level Address Translation: Yes
  - Virtualization Enabled In Firmware: No

- DISM feature check for `VirtualMachinePlatform` was rejected because elevated
  permissions were not available.

## Measured host state

- Total visible memory: 4,088,940 KB (approximately 3.9 GB)
- Free physical memory during the Docker attempt: approximately 762,952 KB
  (about 745 MB)

## Reconstruction status

No NodeODM container was started, no baseline image set was submitted, and no
runtime, peak-RAM, output, or OOM result is available.

## Next step

Continue on a host where firmware virtualization is enabled and Docker can start
the Linux engine. Then run the 18-image Brighton Beach baseline with live verified
low-feature, low point-cloud-quality settings, DSM enabled, and max concurrency 1
or 2.
