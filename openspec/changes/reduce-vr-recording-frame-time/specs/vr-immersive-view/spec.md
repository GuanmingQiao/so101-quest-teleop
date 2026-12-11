# Spec Delta

## ADDED Requirements

### Requirement: Desktop view not drawn in immersive mode
The system SHALL NOT draw the desktop window's view of the scene in immersive mode unless the operator asks for it,
and the keyboard recording controls SHALL keep working while it is not drawn.

#### Scenario: Default immersive session
- **WHEN** the operator starts immersive mode and presses the record, cancel or reset key in the simulator window
- **THEN** the headset view and the key's action work as before, and the window's scene view is not updated

#### Scenario: Asking for the desktop view
- **WHEN** the operator starts immersive mode with the desktop view switched on
- **THEN** the window shows the live scene as before
