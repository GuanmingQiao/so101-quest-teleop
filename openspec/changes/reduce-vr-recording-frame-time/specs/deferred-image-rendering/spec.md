# Spec Delta

## Purpose

Lets demonstrations be recorded without drawing the dataset cameras during the session, with the camera images
rendered afterwards from the saved simulator state.

## ADDED Requirements

### Requirement: Opt-in state-only recording
The system SHALL offer a recording mode that saves, for each dataset frame, the action, the joint state and what is
needed to reproduce the scene, and that does not draw the dataset cameras during the session. Recording with live
images SHALL remain the default.

#### Scenario: Recording an episode as state
- **WHEN** the operator records and saves an episode in state-only mode
- **THEN** the episode is kept as pending rendering and the operator is told so

#### Scenario: Mode not selected
- **WHEN** the operator starts the simulator without selecting state-only mode
- **THEN** episodes are recorded with live images as before

### Requirement: Rendering pending episodes
The system SHALL provide a step, run after the session without a headset or operator, that renders both camera views
for every pending episode and adds each to the dataset with the same features, frame rate, frame count, success flag
and episode metadata as live recording.

#### Scenario: Rendering after a session
- **WHEN** the operator runs the render step on a dataset with pending episodes
- **THEN** the episodes appear in the dataset in the order recorded and load like live-recorded episodes

#### Scenario: Scene or renderer differs from recording
- **WHEN** the render step is run with a scene or renderer setting that differs from the one recorded with
- **THEN** it reports the difference and adds nothing

### Requirement: Rendered images match the recorded motion
Each rendered image SHALL show the scene as it was at its frame: arm and vials in the same positions, with the same
camera framing and lighting as live recording.

#### Scenario: Comparing with live images
- **WHEN** one episode has both live images and rendered images
- **THEN** corresponding frames show the same arm, vial and camera positions, with no lag of one or more frames

### Requirement: Saved state survives a failed render
The system MUST NOT delete or alter a pending episode until it has been added to the dataset.

#### Scenario: Render step interrupted
- **WHEN** the render step fails or is stopped part-way
- **THEN** the unrendered episodes remain pending and running the step again completes them without duplicates
