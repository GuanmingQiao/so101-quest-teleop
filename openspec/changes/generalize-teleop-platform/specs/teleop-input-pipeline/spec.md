# Spec Delta

## MODIFIED Requirements

### Requirement: Input device selection
The system SHALL let the operator select the scene, input and view by name, and SHALL support XR controllers of either
hand on Meta Quest 3 and Pico headsets, hand tracking on those headsets, and an SO-101 leader arm. Isaac Lab scenes
accept the inputs their tasks are built for.

#### Scenario: Selecting the controller hand
- **WHEN** the operator configures the left controller and starts the system
- **THEN** only the left controller moves the arm and works the gripper

#### Scenario: Unknown device name
- **WHEN** the operator names a scene, input or view that does not exist
- **THEN** the system exits before sending any command and lists the available names

### Requirement: Clutched motion
In external scenes, with controller or hand-tracking input, the system SHALL change the arm's target only while the session is running and
the operator holds the clutch, and SHALL treat hand motion as relative to where the clutch was engaged.

#### Scenario: Engaging does not jump
- **WHEN** the operator engages the clutch with the controller or hand anywhere in the room
- **THEN** the arm does not move until the controller or hand moves

#### Scenario: Repositioning the hand
- **WHEN** the operator releases the clutch, moves their hand and engages again
- **THEN** the arm stays still during the repositioning and continues from its held position

### Requirement: Proportional gripper
The system SHALL set the gripper opening continuously from the input: the controller trigger, the distance between
thumb and index finger of the driving hand, or the leader arm's gripper.

#### Scenario: Partial trigger
- **WHEN** the operator holds the trigger halfway while the session is running
- **THEN** the gripper is partly closed

#### Scenario: Leader gripper
- **WHEN** the operator half closes the leader arm's gripper while the session is running
- **THEN** the simulated gripper is partly closed

### Requirement: Session controls
The system SHALL provide actions to start or pause, to stop, and to reset for every input, and SHALL start in a state
that does not move the arm. Every input SHALL have start, pause and reset on the keyboard. In external scenes,
controller input SHALL also have them on the controller.

#### Scenario: Paused session
- **WHEN** the session is paused and the operator moves the input, holding the clutch if it has one
- **THEN** the arm keeps its held position

#### Scenario: Reset
- **WHEN** the operator triggers reset with controller or hand input
- **THEN** the commanded target returns to the configured home pose within the motion limits and no input motion from before the reset is applied

#### Scenario: Keyboard start
- **WHEN** the leader arm is the input and the operator presses the start key
- **THEN** the arm begins to follow the leader arm

### Requirement: Safe behaviour on lost or invalid input
The system SHALL hold the last commanded pose, and SHALL keep sending it, when input is missing, untracked or invalid.

#### Scenario: Controller loses tracking
- **WHEN** the controller or hand stops being tracked while the clutch is held, for the configured grace period (default 1 second) or longer
- **THEN** the arm holds position and, after tracking returns, moves only once the clutch is released and engaged again

#### Scenario: Brief tracking dropout
- **WHEN** the controller or hand stops being tracked while the clutch is held, for less than the grace period
- **THEN** the arm holds position while untracked and then follows again without a new engagement, without jumping to where the hand now is

#### Scenario: Headset disconnects
- **WHEN** the headset disconnects during a session that takes input from it
- **THEN** the arm holds position and the system reports the loss to the operator

#### Scenario: Leader arm unplugged
- **WHEN** the leader arm is unplugged during a session
- **THEN** the arm holds position, the loss is reported, and it moves again only after the operator starts it again

## ADDED Requirements

### Requirement: Hand tracking input
In external scenes, the system SHALL let one tracked hand move the arm while a held pinch of the other hand acts as the clutch, and SHALL
let a second gesture of the other hand reset.

#### Scenario: Moving by hand
- **WHEN** the operator holds the clutch pinch and moves the driving hand forward
- **THEN** the simulated gripper moves forward

#### Scenario: No clutch gesture
- **WHEN** the operator moves the driving hand without the clutch pinch
- **THEN** the arm does not move

### Requirement: Leader arm input
The system SHALL command the simulated SO-101's joints to follow the leader arm's joints while the session is running,
approaching the leader's pose within the motion limits when it starts.

#### Scenario: Starting away from the leader's pose
- **WHEN** the session starts while the leader arm and the simulated arm are in different poses
- **THEN** the simulated arm moves to the leader's pose no faster than the configured rate

#### Scenario: Uncalibrated leader arm
- **WHEN** no calibration is available for the leader arm
- **THEN** the system says how to calibrate it and starts nothing

### Requirement: Adding robots without changing input code
Adding a robot, with any number of joints, MUST NOT require changes to the code for existing inputs or robots.

#### Scenario: Robot with a different joint count
- **WHEN** a developer adds a robot with a joint count other than five arm joints and a gripper
- **THEN** its commands carry its own joint names and the existing SO-101 behaviour is unchanged

### Requirement: Documented extension for other devices
The system SHALL document how to add another Isaac Capture input device, and SHALL list which devices are supported,
which of those have been checked on hardware, and which are not supported.

#### Scenario: Developer with a gamepad
- **WHEN** a developer follows the documented steps to add a device that is not supported
- **THEN** they add new code and a description for it without editing the existing inputs, robots or launcher
