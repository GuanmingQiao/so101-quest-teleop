# isaaclab-lerobot-recording Specification

## Purpose

Saves Quest-driven Isaac Lab SO-101 demonstrations as LeRobot datasets with camera images, comparable to the Seeed
recordings, and keeps the documentation honest about whether that works.

## Requirements

### Requirement: Recording contents are known
The system SHALL record a Quest-driven Isaac Lab session to a file and the contents of that file (fields, step rate,
presence of images) SHALL be written down before any dataset claim is made.

#### Scenario: Inspecting a recording
- **WHEN** a demonstration is recorded with the Quest and the file is opened
- **THEN** the field names, shapes and step rate are listed in the development log, with a statement of whether camera images are present

### Requirement: Camera images in Quest-driven recordings
The system SHALL produce, for a Quest-driven demonstration, a recording that holds a wrist and an external camera image
(640x480) per step, recorded live under Kit XR by a camera variant of the task kept in this repository, on the laptop
GPU, without lowering the recorded image size or quality to gain speed.

#### Scenario: Images present and changing
- **WHEN** a demonstration is recorded with the camera variant
- **THEN** both camera streams exist for every step and their pixels change as the arm moves

#### Scenario: Speed settings do not degrade the video
- **WHEN** a render setting is changed to speed up the headset view
- **THEN** the recorded frames are checked for noise against an earlier clean recording, and a setting that makes them visibly noisier is not kept

### Requirement: Action is the recorded joint target
The converted dataset's `action` SHALL be the joint target the camera variant recorded (`obs/joint_pos_target`, taken
at the step after the one it drives) and its `state` SHALL be the absolute joint positions (`obs/joint_pos_abs`), never
the end-effector pose action of the task and never the relative `obs/joint_pos`.

#### Scenario: Action taken from the recorded target
- **WHEN** a recording is converted
- **THEN** the action of frame t equals `joint_pos_target[t+1]` and the state equals `joint_pos_abs[t]`, converted to the device's units, and the last step of the episode is dropped

#### Scenario: Recording without joint targets
- **WHEN** the recording has no `joint_pos_target` field
- **THEN** conversion is refused with a message naming the missing field, and no guessed action is written

#### Scenario: Frame rate from the recording
- **WHEN** a recording is converted
- **THEN** the dataset frame rate equals one over the environment step time stored in the recording (`dt` times `decimation`, 20 Hz for this task) and no resampling is done

### Requirement: LeRobot dataset comparable to Seeed
The system SHALL convert a recording into a LeRobot dataset whose feature names, array shapes and joint units match a
Seeed SO-101 dataset, and whose frame rate is the rate at which the scene was stepped.

#### Scenario: Comparing two datasets
- **WHEN** the features of the converted dataset and a Seeed dataset are compared
- **THEN** names, shapes and joint units match, and any difference (frame rate, task text) is listed

#### Scenario: Layout drift is caught
- **WHEN** a feature name, shape or dtype of the converted dataset differs from the Seeed reference metadata
- **THEN** the comparison test fails and names the difference

#### Scenario: Playing back
- **WHEN** an episode is played back at its stated frame rate
- **THEN** the motion lasts as long as it did in simulation

### Requirement: Dataset loads and shows real data
The converted dataset SHALL load in the LeRobot tools and show changing images and non-constant action and state.

#### Scenario: Opening in the viewer
- **WHEN** the dataset is opened with `lerobot-dataset-viz`
- **THEN** it loads without error and the images and joint values change over an episode

### Requirement: Output device described separately from conversion
The system SHALL keep the output device's joint names and order, signs, offsets, ranges, units and cameras in a
description separate from the conversion logic, and the conversion SHALL take them only from that description.

#### Scenario: Conversion reads the description only
- **WHEN** the SO-101 description is changed (for example a joint renamed)
- **THEN** the converted dataset's feature names change accordingly, with no change to the conversion code

#### Scenario: A second device
- **WHEN** a recording of a made-up two-joint device is converted with only a new description added
- **THEN** a dataset with that device's joints is written and no conversion code was edited

#### Scenario: Description matches its sources
- **WHEN** the SO-101 signs and offsets are compared with those of the connector's SO-101 profile
- **THEN** they are equal, and the test fails if they differ

### Requirement: Conversion does not need the Seeed project
The conversion SHALL run, and its tests SHALL pass, on a machine that has the Isaac Lab environment and the
`rebot_lerobot` environment but no Seeed project checkout.

#### Scenario: Seeed project absent
- **WHEN** the Seeed project folder is not present
- **THEN** a recording is still converted into a dataset, and only the tests that compare against the live Seeed ranges are skipped

### Requirement: Samples are not presented as demonstrations
The documentation SHALL say that the stock Isaac Lab recorder saves an episode only after a stacking success, and that a
recording made without one (with a local patch) is a sample for checking the pipeline, not a demonstration.

#### Scenario: Recording without a success
- **WHEN** a documented recording procedure produces a file from an episode that did not stack the cubes
- **THEN** the documentation labels it a sample and does not offer it for training

### Requirement: Recording is not lost on conversion failure
The system SHALL keep the original recording until the operator deletes it, so a failed conversion can be repeated.

#### Scenario: Conversion error
- **WHEN** converting the recording fails
- **THEN** the original file is unchanged and the error is reported

### Requirement: No unverified dataset claims
`SETUP.md` and `README.md` SHALL claim LeRobot output from Isaac Lab only after the dataset checks have passed, and
until then SHALL state what the recording contains.

#### Scenario: Dataset checks not yet passed
- **WHEN** the dataset comparison and viewer checks have not both passed
- **THEN** the documentation says Isaac Lab recordings are not yet confirmed as LeRobot datasets, and points to the Seeed pipeline for LeRobot recordings
