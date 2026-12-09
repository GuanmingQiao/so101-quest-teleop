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
The system SHALL give the operator a view of the simulated arm while holding the controller, by headset passthrough with the monitor, by the immersive headset view, or by another documented method that has been checked on hardware. Where a method hides the room, the instructions SHALL say how to stay safe.

#### Scenario: Operating session
- **WHEN** the operator is connected and engaged using passthrough with the monitor
- **THEN** they can see the simulated arm respond and can see their surroundings well enough to stay safe

#### Scenario: Immersive session
- **WHEN** the operator is connected and engaged using the immersive view
- **THEN** they can see the simulated arm respond, and the documented setup keeps their working space clear with the headset's boundary on

### Requirement: Reproducible setup
The system SHALL come with setup instructions for Ubuntu 22.04 that record the tested versions and a check that reports missing prerequisites.

#### Scenario: Missing prerequisite
- **WHEN** a required component or setting is missing at start
- **THEN** the system names it and exits without sending commands

### Requirement: Vials do not pass through the rack
The simulator MUST NOT let a vial pass through the material of the rack, whether the vial is free or held by the gripper.

#### Scenario: Lowering a vial off-centre
- **WHEN** the operator lowers a held vial onto the rack beside a slot
- **THEN** the vial does not sink into the rack

#### Scenario: Placing a vial in a slot
- **WHEN** the operator releases a vial over a slot
- **THEN** it settles in the slot and stays there

### Requirement: A gripped vial stays gripped
The simulator SHALL keep a vial that the gripper has closed on while the arm lifts and moves it, wherever along the vial it is gripped, until the operator opens the gripper.

#### Scenario: Lifting and carrying
- **WHEN** the operator closes the gripper on a vial, near its base or near its top, and moves it to the rack
- **THEN** the vial stays in the gripper

#### Scenario: Releasing
- **WHEN** the operator opens the gripper
- **THEN** the vial is released

### Requirement: Arm stays down at the table limit
While the clutch is engaged, the system MUST NOT raise the arm from the lowest allowed height until the hand is back above the point that corresponds to that height.

#### Scenario: Hand eases back after pushing too low
- **WHEN** the operator moves the hand below the point where the arm stops, then raises it part of the way back
- **THEN** the arm stays at the lowest height

#### Scenario: Lifting
- **WHEN** the operator raises the hand above that point
- **THEN** the arm rises with it

### Requirement: Wired headset connection
The system SHALL offer a documented way to connect the headset to the laptop by USB cable, with the view and controller input working without a network on which the headset and laptop can reach each other. The wireless connection SHALL remain available.

#### Scenario: Session over the cable
- **WHEN** the operator starts a session by the documented wired steps, with the headset and laptop unable to reach each other over Wi-Fi
- **THEN** the headset connects, and controlling the arm and the headset view work

#### Scenario: Cable unplugged
- **WHEN** the cable is unplugged while the operator is engaged
- **THEN** the arm holds still
