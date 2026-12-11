# Spec Delta

## Purpose

Lets a non-technical student turn an Ubuntu 22.04 laptop into one that can run the teleoperation setup, from a
single window.

## ADDED Requirements

### Requirement: Single starting point
The system SHALL open a graphical installer from one command run in a clone of this repository, needing no
software beyond git to be installed first.

#### Scenario: Fresh laptop
- **WHEN** a student runs the command on Ubuntu 22.04 desktop
- **THEN** the installer window opens and lists the steps and their state

### Requirement: Checked, repeatable steps
The system SHALL check each step on the laptop itself before and after acting, and SHALL act only on steps that
are not already satisfied.

#### Scenario: Run again after a restart
- **WHEN** the installer is opened again after a reboot or an interrupted run
- **THEN** finished steps show as done and it continues from the first unfinished one

#### Scenario: A step fails
- **WHEN** a step does not pass its check after acting
- **THEN** the installer names what failed, stops later steps that depend on it and offers to retry

### Requirement: Unsuitable laptop reported first
The system SHALL check the operating system, NVIDIA GPU, memory and free disk space before installing anything.

#### Scenario: Not enough disk
- **WHEN** free disk space is below what the installation needs
- **THEN** the installer says how much is missing and installs nothing

### Requirement: Limited use of administrator rights
The system SHALL ask for the administrator password only for system changes that are missing, and files in the
student's folders SHALL remain owned by the student.

#### Scenario: System already prepared
- **WHEN** all system items are present
- **THEN** no password is asked for

### Requirement: NVIDIA driver is detected or installed
The system SHALL detect the NVIDIA driver and its version, and SHALL offer to install one when it is missing or
older than supported.

#### Scenario: Suitable driver
- **WHEN** a supported driver is running
- **THEN** its version is shown and nothing is changed

#### Scenario: Missing or old driver
- **WHEN** no supported driver is running
- **THEN** the installer offers to install one, explains any restart and Secure Boot screen first, and checks again afterwards

### Requirement: Licences are accepted by the student
The system SHALL show NVIDIA's licence terms and proceed with licence-bound software only after the student
accepts them.

#### Scenario: Declined
- **WHEN** the student declines
- **THEN** the licence-bound software is neither downloaded nor started

### Requirement: Existing Isaac Sim is reused
The system SHALL use an existing standalone Isaac Sim 6.2.0 found in a usual place or chosen by the student.

#### Scenario: Found
- **WHEN** Isaac Sim 6.2.0 is in a usual place
- **THEN** it is reported as found and is not downloaded

#### Scenario: Wrong folder or version
- **WHEN** the student chooses a folder that is not Isaac Sim 6.2.0
- **THEN** the installer says why it cannot be used

#### Scenario: Not installed
- **WHEN** the student says Isaac Sim is not installed
- **THEN** the installer downloads it, verifies it and installs it

### Requirement: Own pinned copies
The system SHALL install all other software at recorded versions in its own folder, and SHALL NOT change copies
the student already has.

#### Scenario: Student has their own clone
- **WHEN** the student has a clone of a required project elsewhere
- **THEN** it is left unchanged

### Requirement: Cached downloads
The system SHALL accept a folder of previously downloaded files, verify them, and download only what is missing
or fails verification.

#### Scenario: Damaged cached file
- **WHEN** a cached file fails verification
- **THEN** it is not used and the file is downloaded instead

### Requirement: Problem report
The system SHALL save the check results and recent logs to one file on request, without passwords or recorded
datasets.

#### Scenario: Student asks for help
- **WHEN** the student chooses to save a problem report
- **THEN** one file is written and its location is shown
