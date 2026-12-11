# portable-setup Specification

## Purpose

Ensures the teleoperation setup works for any user account and install folder, with the same package versions on
every machine.

## Requirements

### Requirement: Selectable workspace folder
The system SHALL let the user choose the folder that holds the Seeed project and LeRobot with a single setting,
and SHALL use the user's home folder when the setting is absent.

#### Scenario: Default location
- **WHEN** the setting is absent and the software is under the home folder
- **THEN** the connector and its scripts find it without further configuration

#### Scenario: Chosen location
- **WHEN** the setting names another folder that holds the software
- **THEN** the connector and its scripts use that folder

#### Scenario: Software missing
- **WHEN** the selected folder does not hold the Seeed project
- **THEN** the system names the missing path and sends no command

### Requirement: Reproducible connector environment
The documented setup SHALL install the connector's packages at recorded versions, for any user account.

#### Scenario: Another user's machine
- **WHEN** a user other than the author follows the documented steps
- **THEN** the packages install at the recorded versions and the automated tests pass
