# Spec Delta

## Purpose

Drives scenes that run outside Isaac Lab, such as the Seeed vial scene, through one connector per robot.

## ADDED Requirements

### Requirement: A scene is described by data
The system SHALL take everything particular to an external scene from its scene description: the robot, where the
robot stands, the allowed workspace, the headset's starting viewpoint, how to start the scene and where to send
commands.

#### Scenario: Moved robot
- **WHEN** a developer changes the robot's placement or workspace in a scene description
- **THEN** the next session uses the new values without code changes

### Requirement: One connector per robot
The system MUST drive every external scene of the same robot with the same robot and input code.

#### Scenario: Second SO-101 scene
- **WHEN** a developer adds another SO-101 scene
- **THEN** every supported input drives it after adding only a scene description and the scene's own files

### Requirement: Generic host for simple scenes
The system SHALL provide an Isaac Sim program that opens a scene file containing a supported robot, shows it in the
headset or on screen and moves the robot as commanded, with no code written for that scene.

#### Scenario: Custom scene with an SO-101
- **WHEN** a developer describes a scene file that contains an SO-101 and runs it with the generic host
- **THEN** the arm follows the chosen input

#### Scenario: Recording is requested
- **WHEN** the operator asks to record a scene run by the generic host
- **THEN** the system says recording is not available for it and starts nothing

### Requirement: Documented host interface
The system SHALL document the command messages and behaviour an external program needs to act as a scene host.

#### Scenario: Existing simulation program
- **WHEN** a developer's own program accepts the documented messages and has a scene description
- **THEN** the launcher can start it and the connector drives it

### Requirement: Scene holds when commands stop
A scene host provided by this repository SHALL hold the robot's last position when commands stop arriving.

#### Scenario: Connector stops
- **WHEN** commands stop during a session
- **THEN** the robot stays where it was
