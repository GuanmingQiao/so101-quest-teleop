# Spec Delta

## MODIFIED Requirements

### Requirement: Operator can see the simulated arm
The system SHALL give the operator a view of the simulated arm while holding the controller, by headset passthrough with the monitor, by the immersive headset view, or by another documented method that has been checked on hardware. Where a method hides the room, the instructions SHALL say how to stay safe.

#### Scenario: Operating session
- **WHEN** the operator is connected and engaged using passthrough with the monitor
- **THEN** they can see the simulated arm respond and can see their surroundings well enough to stay safe

#### Scenario: Immersive session
- **WHEN** the operator is connected and engaged using the immersive view
- **THEN** they can see the simulated arm respond, and the documented setup keeps their working space clear with the headset's boundary on

## ADDED Requirements

### Requirement: Vials do not pass through the rack
The simulator MUST NOT let a vial pass through the material of the rack, whether the vial is free or held by the gripper.

#### Scenario: Lowering a vial off-centre
- **WHEN** the operator lowers a held vial onto the rack beside a slot
- **THEN** the vial does not sink into the rack

#### Scenario: Placing a vial in a slot
- **WHEN** the operator releases a vial over a slot
- **THEN** it settles in the slot and stays there

### Requirement: A gripped vial stays gripped
The simulator SHALL keep a vial that the gripper has closed on while the arm lifts and moves it, wherever along the vial it is gripped, until the operator opens the gripper.

#### Scenario: Lifting and carrying
- **WHEN** the operator closes the gripper on a vial, near its base or near its top, and moves it to the rack
- **THEN** the vial stays in the gripper

#### Scenario: Releasing
- **WHEN** the operator opens the gripper
- **THEN** the vial is released

### Requirement: Arm stays down at the table limit
While the clutch is engaged, the system MUST NOT raise the arm from the lowest allowed height until the hand is back above the point that corresponds to that height.

#### Scenario: Hand eases back after pushing too low
- **WHEN** the operator moves the hand below the point where the arm stops, then raises it part of the way back
- **THEN** the arm stays at the lowest height

#### Scenario: Lifting
- **WHEN** the operator raises the hand above that point
- **THEN** the arm rises with it

### Requirement: Wired headset connection
The system SHALL offer a documented way to connect the headset to the laptop by USB cable, with the view and controller input working without a network on which the headset and laptop can reach each other. The wireless connection SHALL remain available.

#### Scenario: Session over the cable
- **WHEN** the operator starts a session by the documented wired steps, with the headset and laptop unable to reach each other over Wi-Fi
- **THEN** the headset connects, and controlling the arm and the headset view work

#### Scenario: Cable unplugged
- **WHEN** the cable is unplugged while the operator is engaged
- **THEN** the arm holds still
