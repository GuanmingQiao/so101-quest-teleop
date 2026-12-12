# Spec Delta

## MODIFIED Requirements

### Requirement: Hand-following in the expected directions
With controller or hand-tracking input, the system SHALL move the simulated gripper in the same direction as the
operator's hand for forward, back, left, right, up and down, as seen by an operator facing the documented direction,
and SHALL turn the wrist in the same sense as the hand twist.

#### Scenario: Moving forward
- **WHEN** the operator moves the engaged controller or tracked hand forward
- **THEN** the simulated gripper moves forward relative to the robot

#### Scenario: Twisting the wrist
- **WHEN** the operator twists the engaged controller or tracked hand clockwise
- **THEN** the simulated wrist rolls in the matching direction

### Requirement: Motion limits
The system MUST keep every command inside the SO-101 joint ranges, above the table, and below a configured change per
control step. Commands from controller or hand input MUST also stay inside a configured workspace.

#### Scenario: Target outside the workspace
- **WHEN** the operator moves a controller or hand beyond the workspace boundary or below the table height
- **THEN** the commanded target stays at the boundary

#### Scenario: Leader arm pushed below the table
- **WHEN** the leader arm is moved to a pose that would put the simulated gripper below the table height
- **THEN** the commanded gripper stays above the table

#### Scenario: Sudden jump in input
- **WHEN** the input jumps by a large distance between two steps
- **THEN** the arm approaches it at no more than the configured rate

#### Scenario: Unreachable pose
- **WHEN** the requested pose cannot be reached by the five-joint arm
- **THEN** the arm moves to a nearby reachable pose without sudden joint flips

### Requirement: Consistent restart after scene reset
The system SHALL provide a documented reset procedure for each input, after which the arm stays at its home pose with
controller or hand input, and at the leader arm's pose with leader input, both when starting and between episodes.

#### Scenario: Between episodes
- **WHEN** the operator follows the reset procedure with controller or hand input
- **THEN** the arm does not move back toward its previous position

#### Scenario: Between episodes with the leader arm
- **WHEN** the operator resets the scene while the leader arm is still
- **THEN** the arm settles at the leader arm's pose and stays there

#### Scenario: Starting up
- **WHEN** the system starts and connects to a freshly loaded scene
- **THEN** the arm does not move until the operator engages the clutch or starts the session

### Requirement: Wired headset connection
The system SHALL offer a documented way to connect a Quest 3 or Pico headset to the laptop by USB cable, with the view
and controller input working without a network on which the headset and laptop can reach each other. The wireless
connection SHALL remain available.

#### Scenario: Session over the cable
- **WHEN** the operator starts a session by the documented wired steps, with the headset and laptop unable to reach each other over Wi-Fi
- **THEN** the headset connects, and controlling the arm and the headset view work

#### Scenario: Cable unplugged
- **WHEN** the cable is unplugged while the operator is engaged
- **THEN** the arm holds still
