# Spec Delta

## MODIFIED Requirements

### Requirement: Immersive view of the live simulation
The system SHALL offer a mode in which a Quest 3 or Pico headset shows the running simulation in stereo 3D, with the
view following the operator's head, while any supported input drives the arm.

#### Scenario: Teleoperating in the headset
- **WHEN** the operator engages the clutch and moves the controller in immersive mode
- **THEN** they see the arm move in the headset, and can lean to look at the gripper and vials from another angle

#### Scenario: Pico headset
- **WHEN** the operator runs the immersive view with a Pico headset
- **THEN** they see the scene in stereo and the view follows their head

## ADDED Requirements

### Requirement: View is chosen separately from input
The system SHALL let the headset be used as the view alone, with the arm driven by an input that is not part of the
headset.

#### Scenario: Leader arm with headset view
- **WHEN** the operator chooses the leader arm as input and the headset as view
- **THEN** the leader arm drives the robot and the headset shows the scene, with no controller or tracked hand needed

#### Scenario: Leader arm without a headset
- **WHEN** the operator chooses the leader arm and the on-screen view with no headset connected
- **THEN** the session runs and the scene is visible on the computer screen
