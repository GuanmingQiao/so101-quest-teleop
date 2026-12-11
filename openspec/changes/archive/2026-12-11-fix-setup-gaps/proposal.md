# Proposal

## Why

The setup only works as written on the author's laptop: parts assume folders directly under the home folder, the
lock file names the author's own path, and [SETUP.md](../../../../SETUP.md) has gaps that would stop a new user.
Students will follow these steps, and `add-guided-installer` depends on the fixes.

## What Changes

- The folder holding the Seeed project and LeRobot can be changed with one setting; the home folder stays the
  default.
- `requirements.lock.txt` contains no author-specific path, and SETUP.md installs the connector environment from
  it.
- SETUP.md covers the developer team and account verification needed for developer mode (after checking them
  against Meta's documentation) and the Secure Boot screen during driver installation.
- SETUP.md troubleshooting points to the correct step for the USB rule.
- The "CloudXR is not running" message suggests the USB start command.

## Capabilities

### New Capabilities
- `portable-setup`: the documented setup works for any user account and chosen folder, with the same package
  versions.

### Modified Capabilities

None. Teleoperation behaviour does not change.

## Impact

- `teleop_connector/`: configuration, preflight, sink default, entry point, three scripts, lock file, tests.
- SETUP.md and ARCHITECTURE.md.
- Existing installs under the home folder keep working without changes.
