# Spec Delta

## Purpose

Starts, monitors and stops a teleoperation session from the installer window instead of three terminals.

## ADDED Requirements

### Requirement: One-action start
The system SHALL start the parts of a session in order from one action, waiting for each to be ready, and SHALL
tell the student when to act in the headset or the simulator.

#### Scenario: Normal start
- **WHEN** the student chooses Start with the headset ready
- **THEN** the session starts and the student is told to click Start XR and press A twice

#### Scenario: A part does not become ready
- **WHEN** a part fails or takes too long
- **THEN** the student is told which one, and the parts already started are stopped

### Requirement: Safe stop
The system SHALL stop every part it started from one action, and MUST NOT close the simulator while an episode is
being saved.

#### Scenario: Stop during a save
- **WHEN** the student chooses Stop while an episode is being saved
- **THEN** the system says it is waiting and stops once the save has finished
