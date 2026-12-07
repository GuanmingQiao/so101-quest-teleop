# so101-sim-teleop Specification

## Purpose

Defines how motion commands drive the simulated SO-101 in the Seeed Isaac Sim project, safely enough and compatibly enough to record demonstrations for training.

## Requirements

### Requirement: Hand-following in the expected directions
The system SHALL move the simulated gripper in the same direction as the operator's hand for forward, back, left, right, up and down, as seen by an operator facing the documented direction, and SHALL turn the wrist in the same sense as the controller twist.

#### Scenario: Moving forward
- **WHEN** the operator moves the engaged controller forward
- **THEN** the simulated gripper moves forward relative to the robot

#### Scenario: Twisting the wrist
- **WHEN** the operator twists the engaged controller clockwise
- **THEN** the simulated wrist rolls in the matching direction

### Requirement: Motion limits
The system MUST keep every command inside the SO-101 joint ranges, inside a configured workspace that is above the table, and below a configured change per control step.

#### Scenario: Target outside the workspace
- **WHEN** the operator moves beyond the workspace boundary or below the table height
- **THEN** the commanded target stays at the boundary

#### Scenario: Sudden jump in input
- **WHEN** the input position jumps by a large distance between two steps
- **THEN** the arm approaches it at no more than the configured rate

#### Scenario: Unreachable pose
- **WHEN** the requested pose cannot be reached by the five-joint arm
- **THEN** the arm moves to a nearby reachable pose without sudden joint flips

### Requirement: Compatibility with demonstration recording
The system SHALL send commands that the unmodified Seeed simulator accepts, so that recorded episodes contain the commanded action, the simulated joint state and both camera views.

#### Scenario: Recording an episode
- **WHEN** the operator records and saves an episode while teleoperating
- **THEN** the dataset contains non-empty action and state values and changing images from the wrist and overhead cameras

#### Scenario: Holding still while recording
- **WHEN** the operator releases the clutch for several seconds during recording
- **THEN** recording continues and the simulator does not report stale input

### Requirement: Consistent restart after scene reset
The system SHALL provide a documented reset procedure after which the arm stays at its home pose, both when starting and between episodes.

#### Scenario: Between episodes
- **WHEN** the operator follows the reset procedure
- **THEN** the arm does not move back toward its previous position

#### Scenario: Starting up
- **WHEN** the system starts and connects to a freshly loaded scene
- **THEN** the arm does not move until the operator engages the clutch

### Requirement: Operator can see the simulated arm
The system SHALL give the operator a view of the simulated arm while holding the controller, by headset passthrough with the monitor or by another documented method that has been checked on hardware.

#### Scenario: Operating session
- **WHEN** the operator is connected and engaged
- **THEN** they can see the simulated arm respond and can see their surroundings well enough to stay safe

### Requirement: Reproducible setup
The system SHALL come with setup instructions for Ubuntu 22.04 that record the tested versions and a check that reports missing prerequisites.

#### Scenario: Missing prerequisite
- **WHEN** a required component or setting is missing at start
- **THEN** the system names it and exits without sending commands
