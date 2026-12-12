# Spec Delta

## Purpose

Lets an operator choose a combination of scene, input and view and run it with one command, without knowing which
processes it takes.

## ADDED Requirements

### Requirement: Listing the available combinations
The system SHALL list every known scene with the inputs and views it accepts, and SHALL mark each combination as
verified on hardware or not.

#### Scenario: Asking what can be run
- **WHEN** the operator asks for the list
- **THEN** each scene is shown with its accepted inputs and views and each combination's verification status

#### Scenario: A developer adds a scene
- **WHEN** a developer adds a scene description and no launcher code
- **THEN** the scene appears in the list and can be chosen

### Requirement: Running a combination with one command
The system SHALL start every process the chosen scene, input and view need, in a working order, from one command, and
SHALL tell the operator each step that has to be done by hand.

#### Scenario: Starting a session
- **WHEN** the operator runs a valid combination on a prepared computer
- **THEN** all processes start without further commands, and any manual step is printed when it is due

#### Scenario: Stopping a session
- **WHEN** the operator stops the session
- **THEN** every process the command started has ended

### Requirement: Invalid combinations are refused
The system SHALL refuse a combination that cannot work before starting any process, stating why and what would work.

#### Scenario: Input the scene does not accept
- **WHEN** the operator asks for an input that the scene does not accept
- **THEN** nothing starts and the accepted inputs for that scene are listed

#### Scenario: View the input cannot use
- **WHEN** the operator asks for a view that the chosen input and scene cannot use together
- **THEN** nothing starts and the usable views are listed

### Requirement: Prerequisites checked before starting
The system SHALL check what the chosen combination needs, name everything missing and start nothing when anything is
missing. It SHALL offer the same check without starting a session.

#### Scenario: Missing leader arm
- **WHEN** the operator chooses the leader arm and it is not connected or not readable
- **THEN** the system says so and starts nothing

#### Scenario: Check only
- **WHEN** the operator asks to check a combination
- **THEN** the result is reported and no process is started

### Requirement: A failed process ends the session
The system SHALL report which process stopped unexpectedly and SHALL stop the others.

#### Scenario: Simulator crashes
- **WHEN** the simulator exits during a session
- **THEN** the operator is told it was the simulator, where its log is, and the remaining processes are stopped

### Requirement: Stopping does not lose a saved episode
The system MUST NOT end the simulator or the dataset writer while an episode the operator has chosen to save is still
being written.

#### Scenario: Stop during a save
- **WHEN** the operator stops the session while an episode is being written
- **THEN** the system waits for the save to finish, saying that it is waiting, before ending that process
