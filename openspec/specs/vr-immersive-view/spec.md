# vr-immersive-view Specification

## Purpose

Defines the operator's immersive headset view of the simulated SO-101 workspace, so that demonstrations can be performed with depth perception and without watching a monitor.

## Requirements

### Requirement: Immersive view of the live simulation
The system SHALL offer a mode in which the headset shows the running simulation in stereo 3D, with the view following the operator's head, while the controller drives the arm.

#### Scenario: Teleoperating in the headset
- **WHEN** the operator engages the clutch and moves the controller in immersive mode
- **THEN** they see the arm move in the headset, and can lean to look at the gripper and vials from another angle

### Requirement: Consistent starting viewpoint
The system SHALL place the operator behind the robot, facing the way the robot faces, with the table at a comfortable working height, without adjusting the view by hand each session.

#### Scenario: New session
- **WHEN** the operator starts immersive mode by the documented steps, with the headset recentred
- **THEN** the table and robot are in front of them and moving the hand forward, left and up moves the gripper forward, left and up as seen

#### Scenario: Controller buttons do not move the viewpoint
- **WHEN** the operator uses any controller button, stick, grip or trigger
- **THEN** the operator's position in the scene does not change

### Requirement: Usable while recording
The system MUST keep the view following head movement without sustained judder while the simulation runs and records, and MUST NOT record fewer frames per real second than flat-screen mode by more than 10%.

#### Scenario: Recording in immersive mode
- **WHEN** the operator records an episode of at least 60 seconds
- **THEN** the operator reports no sustained judder and the recorded frame rate meets the limit

### Requirement: Recorded data unaffected by viewing aids
The system MUST NOT let the operator's viewpoint or other viewing aids appear in or change the recorded camera images, actions or states.

#### Scenario: Inspecting a recorded episode
- **WHEN** an episode recorded in immersive mode is inspected
- **THEN** its camera views match flat-screen recordings in framing and quality, with no headset-related object visible

### Requirement: Flat-screen mode preserved
The system SHALL keep flat-screen teleoperation working as before when immersive mode is not selected.

#### Scenario: Starting without immersive mode
- **WHEN** the operator starts the simulator without selecting immersive mode
- **THEN** it behaves as before, including keyboard keys and recording
