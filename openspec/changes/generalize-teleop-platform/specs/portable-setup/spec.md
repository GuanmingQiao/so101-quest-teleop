# Spec Delta

## MODIFIED Requirements

### Requirement: Selectable workspace folder
The system SHALL let the user choose the folder that holds the Seeed project, LeRobot, Isaac Lab and the built device
plugins with a single setting, and SHALL use the user's home folder when the setting is absent.

#### Scenario: Default location
- **WHEN** the setting is absent and the software is under the home folder
- **THEN** the system and its scripts find it without further configuration

#### Scenario: Chosen location
- **WHEN** the setting names another folder that holds the software
- **THEN** the system and its scripts use that folder

#### Scenario: Software missing
- **WHEN** the selected folder does not hold software that the chosen combination needs
- **THEN** the system names the missing path and sends no command

## ADDED Requirements

### Requirement: Reproducible Isaac Lab environment and plugins
The documented setup SHALL install Isaac Lab and its packages, and build each device plugin, at recorded versions, for
any user account.

#### Scenario: Another user's machine
- **WHEN** a user other than the author follows the documented steps for Isaac Lab and the leader arm
- **THEN** the recorded versions are installed and the check command reports nothing missing

### Requirement: Each part is installed only when needed
The system SHALL run a combination when the software that combination needs is present, whether or not the rest is
installed.

#### Scenario: No Isaac Lab
- **WHEN** Isaac Lab is not installed and the operator runs a Seeed scene
- **THEN** the session starts
