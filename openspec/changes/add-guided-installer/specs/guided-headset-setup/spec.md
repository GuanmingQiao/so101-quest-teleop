# Spec Delta

## Purpose

Walks a student through connecting a staff-prepared Quest 3 over USB and confirms the laptop can use it.

## ADDED Requirements

### Requirement: Guided connection
The system SHALL tell the student what to do next from the headset's detected state, and SHALL report success
only when the laptop can use the headset.

#### Scenario: Nothing detected
- **WHEN** no headset is detected
- **THEN** the student is told to check the cable and that developer mode is on

#### Scenario: Not yet allowed
- **WHEN** the headset has not allowed this laptop
- **THEN** the student is told to put it on and accept USB debugging

#### Scenario: No permission
- **WHEN** the laptop lacks permission for the USB device
- **THEN** the student is offered the fix and asked to replug

#### Scenario: Ready
- **WHEN** the headset is detected and allowed
- **THEN** the step shows as done
