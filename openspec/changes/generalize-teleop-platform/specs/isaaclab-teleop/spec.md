# Spec Delta

## Purpose

Runs Isaac Lab scenes with the supported inputs and the headset view, using what Isaac Lab and Isaac Capture already
provide instead of connector code.

## ADDED Requirements

### Requirement: Isaac Lab scenes run without connector code
The system SHALL run an Isaac Lab task that declares a teleoperation pipeline, including tasks for robots other than
the SO-101, without any connector code from this repository.

#### Scenario: SO-101 stacking with a controller
- **WHEN** the operator runs the SO-101 stacking scene with XR controllers
- **THEN** the simulated SO-101 follows the controller

#### Scenario: Another robot
- **WHEN** the operator runs a catalogued scene with a robot that is not an SO-101
- **THEN** that robot follows the chosen input, with no code added to this repository for it

### Requirement: Accepted inputs come from the task
The system SHALL offer for an Isaac Lab scene only the inputs that its tasks are built for.

#### Scenario: Leader arm on a controller-only scene
- **WHEN** the operator chooses the leader arm for a scene that has no leader-arm task
- **THEN** the combination is refused before anything starts

### Requirement: Isaac Lab scenes are visible in the headset
The system SHALL show a running Isaac Lab scene in the headset in stereo 3D when the headset view is chosen.

#### Scenario: Headset view
- **WHEN** the operator runs an Isaac Lab scene with the headset view and connects the headset
- **THEN** they see the robot and the scene in the headset and the view follows their head

### Requirement: Leader arm drives the Isaac Lab SO-101
The system SHALL let an SO-101 leader arm drive the SO-101 in the SO-101 stacking scene, joint for joint.

#### Scenario: Mirroring the leader
- **WHEN** the session is started and the operator moves one joint of the leader arm
- **THEN** the matching joint of the simulated arm moves the same way

### Requirement: Unlisted tasks can be tried
The system SHALL let the operator run an Isaac Lab task that is not catalogued, saying that it is unverified.

#### Scenario: Running a task by its name
- **WHEN** the operator names an Isaac Lab task that is not in the list
- **THEN** it is started with a notice that it has not been checked

### Requirement: Custom Isaac Lab scenes without changing Isaac Lab
The system SHALL let a developer add an Isaac Lab scene in this repository, without editing the Isaac Lab
installation and without connector code.

#### Scenario: New scene
- **WHEN** a developer follows the documented steps to add a task with a teleoperation pipeline
- **THEN** the operator can run it by choosing it from the list
