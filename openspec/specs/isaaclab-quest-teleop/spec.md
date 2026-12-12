# isaaclab-quest-teleop Specification

## Purpose

Lets an operator drive an Isaac Lab SO-101 scene with the Quest 3 controller over the USB cable, using what Isaac Lab
and Isaac Capture already provide and no connector code from this repository.

## Requirements

### Requirement: Isaac Lab scene driven by the Quest over the cable
The system SHALL let the operator run the Isaac Lab SO-101 stacking task with the Quest 3 right controller, with
headset video and control carried over the USB cable, and without any connector code from this repository.

#### Scenario: Arm follows the controller
- **WHEN** the operator has started the session in the documented order, pressed Play and holds the right grip while moving the hand
- **THEN** the simulated arm follows the hand and the trigger closes the gripper

### Requirement: Session starts only after the headset connects late
The documentation SHALL give the order in which the pieces are started, and the session SHALL be reported as running
only when Isaac Lab confirms that teleoperation is active.

#### Scenario: Play pressed before Isaac Lab is ready
- **WHEN** the headset client was connected before Isaac Lab finished starting and the operator presses Play
- **THEN** the documentation tells the operator that nothing happens in that case and to connect the client after Isaac Lab is running

#### Scenario: Confirmation of start
- **WHEN** the operator presses Play after the documented order
- **THEN** Isaac Lab prints that teleoperation is activated and the simulation steps

### Requirement: Isaac Lab starts without its own CloudXR
The documented Isaac Lab command SHALL tell Isaac Lab not to start its own CloudXR when the cable service is already
running, so the two do not conflict.

#### Scenario: Service already running
- **WHEN** the Isaac Capture service is running with the cable flags and Isaac Lab is started with the documented option
- **THEN** Isaac Lab starts and attaches to the running service without an "already serving" error

### Requirement: Kit XR session with cameras
The documentation SHALL give the start procedure for the camera variant of the task under Kit XR (`--xr`, the
`isaacsim` extra, `physics=isaacsim_physx`, the task registered with `--external_callback` and `PYTHONPATH`), SHALL say
that the headset shows the XR camera and not the recorded cameras, and SHALL give the speed settings that are applied.

#### Scenario: Session with cameras
- **WHEN** the operator follows the documented procedure, connects the headset after the simulation has loaded and presses Play
- **THEN** Isaac Lab prints that teleoperation is activated, the arm follows the controller and a recording holds both camera streams

#### Scenario: Scene appears empty
- **WHEN** the scene is empty in the headset and on the laptop right after start
- **THEN** the documentation tells the operator that loading can take a few minutes and to wait before restarting

### Requirement: One Isaac Capture version
Both Python environments (the connector's and Isaac Lab's) SHALL use the same Isaac Capture release, and that release
SHALL be a tagged release. The documentation SHALL name it and tell the reader to pin to the latest tagged release.

#### Scenario: Versions compared
- **WHEN** the Isaac Capture version is read from each environment
- **THEN** both report the version named in `SETUP.md`

### Requirement: Documentation states what has been verified
The documentation SHALL describe the Isaac Lab and Quest procedure only as far as it has been run on hardware, and
SHALL say which parts are not verified.

#### Scenario: Unverified step
- **WHEN** a step of the procedure has not been run on the headset
- **THEN** the documentation marks it as unverified or leaves it out
