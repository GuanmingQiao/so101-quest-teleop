# Proposal

## Why

Students at a higher education institute need to get Quest 3 teleoperation of the simulated SO-101 running on
school-owned Ubuntu 22.04 laptops, many without technical background. Today that means following
[SETUP.md](../../../SETUP.md) by hand: ten setup steps and three terminals per session, on paths and versions that
were only tried on the author's laptop.

## What Changes

- A graphical installer in this repository that guides a student through three parts: installing software,
  connecting the headset, and running the simulation.
- Every step checks, fixes and checks again, so the installer can be re-run after a reboot, a failure or a
  partial install. The same checks diagnose a broken laptop.
- Students have sudo. The password is used only for system steps (driver, apt packages, coturn service, USB
  rule); everything else is installed as the student.
- An existing Isaac Sim 6.2.0 is detected; otherwise the student can browse to it, or the installer fetches it.
- Other pinned software (Seeed project, Seeed LeRobot, connector environment) is installed into a folder the
  installer manages. A student's own copies are left unchanged.
- Large downloads can come from an optional USB drive or shared folder, checked against checksums, with
  downloading from the internet as the fallback.
- One "Start" action replaces the three terminals, and "Stop" closes everything.
- A "Save a problem report" action bundles check results and logs.
- Builds on the `fix-setup-gaps` change, which is done first: selectable install folder, portable lock file and
  corrected guide.

## Capabilities

### New Capabilities
- `guided-installation`: checking a laptop, installing the pinned software, reusing an existing Isaac Sim,
  resuming, offline sources and problem reports.
- `guided-headset-setup`: walking a student through connecting a staff-prepared headset over USB and confirming
  it is ready.
- `guided-session`: starting, monitoring and stopping a teleoperation session from one place.

### Modified Capabilities

None. Teleoperation behaviour does not change.

## Impact

- New installer code and tests in this repository.
- Depends on `fix-setup-gaps`.
- SETUP.md and ARCHITECTURE.md.
- Students' laptops: system packages, NVIDIA driver, a udev rule and a disabled coturn service.
- Hardware: NVIDIA's stated minimum for Isaac Sim 6.2.0 is 16 GB of GPU memory and 32 GB of RAM. The target of
  8 GB has not been tried on 8 GB hardware; the operator chose to proceed on the memory measured so far.
- Licensing: whether the school may pass the Isaac Sim zip to students is unconfirmed.
