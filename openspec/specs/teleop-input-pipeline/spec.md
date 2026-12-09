# teleop-input-pipeline Specification

## Purpose

Defines how operator input from a selected device is turned into motion commands, so that devices can be added or swapped without changing how the robot is driven.

## Requirements

### Requirement: Input device selection
The system SHALL let the operator select the input device and the target robot by name in configuration, and SHALL support a Meta Quest 3 controller of either hand.

#### Scenario: Selecting the controller hand
- **WHEN** the operator configures the left controller and starts the system
- **THEN** only the left controller moves the arm and works the gripper

#### Scenario: Unknown device name
- **WHEN** the configuration names a device or robot that does not exist
- **THEN** the system exits before sending any command and lists the available names

### Requirement: Clutched motion
The system SHALL change the arm's target only while the session is running and the operator holds the clutch, and SHALL treat hand motion as relative to where the clutch was engaged.

#### Scenario: Engaging does not jump
- **WHEN** the operator engages the clutch with the controller anywhere in the room
- **THEN** the arm does not move until the controller moves

#### Scenario: Repositioning the hand
- **WHEN** the operator releases the clutch, moves their hand and engages again
- **THEN** the arm stays still during the repositioning and continues from its held position

### Requirement: Proportional gripper
The system SHALL set the gripper opening continuously from the controller trigger.

#### Scenario: Partial trigger
- **WHEN** the operator holds the trigger halfway while the session is running
- **THEN** the gripper is partly closed

### Requirement: Session controls
The system SHALL provide controller actions to start or pause, to stop, and to reset, and SHALL start in a state that does not move the arm.

#### Scenario: Paused session
- **WHEN** the session is paused and the operator holds the clutch and moves
- **THEN** the arm keeps its held position

#### Scenario: Reset
- **WHEN** the operator triggers reset
- **THEN** the commanded target returns to the configured home pose within the motion limits and no input motion from before the reset is applied

### Requirement: Safe behaviour on lost or invalid input
The system SHALL hold the last commanded pose, and SHALL keep sending it, when input is missing, untracked or invalid.

#### Scenario: Controller loses tracking
- **WHEN** the controller stops being tracked while the clutch is held, for the configured grace period (default 1 second) or longer
- **THEN** the arm holds position and, after tracking returns, moves only once the clutch is released and engaged again

#### Scenario: Brief tracking dropout
- **WHEN** the controller stops being tracked while the clutch is held, for less than the grace period
- **THEN** the arm holds position while untracked and then follows again without a new squeeze, without jumping to where the hand now is

#### Scenario: Headset disconnects
- **WHEN** the headset disconnects during a session
- **THEN** the arm holds position and the system reports the loss to the operator

### Requirement: Adding devices without changing the control path
The system SHALL accept devices that produce either a hand-style target (a pose plus gripper value) or a joint-style target (joint positions), and adding a device of either kind MUST NOT require changes to the code for existing devices, robot control or command sending.

#### Scenario: New joint-style device
- **WHEN** a developer adds a device that reports joint positions
- **THEN** its commands reach the robot without inverse kinematics, and the joint limits still apply

#### Scenario: Developing without hardware
- **WHEN** a developer runs the automated tests on a computer with no headset and no GPU
- **THEN** the control path is exercised using a simulated input source
