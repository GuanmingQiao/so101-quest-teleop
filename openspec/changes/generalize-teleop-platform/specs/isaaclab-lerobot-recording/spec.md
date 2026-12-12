# Spec Delta

## Purpose

Saves demonstrations from Isaac Lab scenes as LeRobot datasets with camera images, usable by the same training tools
as the Seeed recordings.

## ADDED Requirements

### Requirement: Recording to a LeRobot dataset
The system SHALL turn a recording session in a camera-equipped Isaac Lab scene into a LeRobot dataset holding the
commanded action, the simulated joint state, the wrist and external camera images and the task description.

#### Scenario: Record and inspect
- **WHEN** the operator records a successful demonstration in the SO-101 stacking scene and ends the session
- **THEN** a LeRobot dataset exists that loads, with changing images from both cameras and non-empty action and state

### Requirement: Same layout as Seeed SO-101 recordings
The system SHALL use the same field names, joint order, joint units and image size for SO-101 data as the Seeed
recordings.

#### Scenario: Comparing two datasets
- **WHEN** the features of an Isaac Lab SO-101 dataset and a Seeed SO-101 dataset are compared
- **THEN** their names, shapes and joint units match

### Requirement: Dataset timing matches the simulation
The system SHALL set the dataset frame rate to the rate at which the scene is stepped in simulation time.

#### Scenario: Playing back an episode
- **WHEN** a recorded episode is played back at its stated frame rate
- **THEN** the motion has the same duration as it had in simulation time

### Requirement: Only successful demonstrations are kept
The system SHALL save a demonstration only when the task's success condition is met, and SHALL tell the operator this
and how many have been saved.

#### Scenario: Abandoned attempt
- **WHEN** the operator resets before the task succeeds
- **THEN** that attempt is not in the dataset and the saved count does not change

### Requirement: Raw recording is kept
The system SHALL keep the raw recording until the operator deletes it, and SHALL be able to build the dataset from it
again.

#### Scenario: Conversion fails
- **WHEN** building the LeRobot dataset fails
- **THEN** the raw recording is intact, the error is reported and the conversion can be run again

### Requirement: Recording is refused where it cannot work
The system SHALL refuse to record a scene that has no recording cameras, stating that, before starting anything.

#### Scenario: Scene without cameras
- **WHEN** the operator asks to record a scene that has no camera setup
- **THEN** nothing starts and the reason is given
