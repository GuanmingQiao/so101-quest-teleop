# How Isaac Capture, Isaac Sim and LeRobot fit together

This note follows **one example** from your hand to the simulated arm.

> **The example:** you hold the grip button on a Quest 3 controller, move your hand **30 cm forward**, and pull the trigger **halfway**.

The numbers are made up to show the idea. Nothing here has been run on hardware.

## 1. Definitions

| Term | What it is | In the example |
|---|---|---|
| **Isaac Capture** | NVIDIA library that reads input devices and can reshape that input for a robot | Reads your 30 cm hand movement and half-pulled trigger |
| **Isaac Sim** | NVIDIA's robot simulator: the virtual arm, table, objects and cameras | Moves the virtual SO-101 and renders the camera views |
| **LeRobot** | Hugging Face robotics library: dataset format, training and tools such as a kinematics solver | Solves the joint angles, and defines the format the episode is saved in |
| **Retargeting** | Converting what the human did into what the robot should be asked to do | "Hand moved 30 cm" becomes "gripper should move 15 cm" (scale 0.5) |
| **Inverse kinematics (IK)** | Finding the joint angles that put the gripper at a wanted pose | "Gripper 35 cm forward" becomes five arm joint angles |

Inside Isaac Capture there are two kinds of part:

- A **source node** reads a device. It knows about the Quest, not the robot.
- A **retargeter** reshapes that reading. It can be specific to a robot.

## 2. Why custom code is needed between Isaac Capture and Isaac Sim

### Step A: Isaac Capture reads and retargets

The gripper starts 20 cm in front of the robot's base. The SO-101 clutch retargeter scales your 30 cm to 15 cm. The gripper retargeter turns the half-pulled trigger into `0.5` (0 is open, 1 is closed).

The result is an **8-number action**:

```
[ pos_x, pos_y, pos_z,   quat_x, quat_y, quat_z, quat_w,   gripper ]
  where the gripper      which way it should point         how closed
  should be (35 cm out)                                    (0.5)
```

### Step B: the gap

The Seeed simulator script does not accept this. It accepts **six joint values**:

```
[ Rotation, Pitch, Elbow, Wrist_Pitch, Wrist_Roll, Jaw ]   (radians)
```

Three position numbers and four orientation numbers do not say how far to bend the elbow. IK has to work that out. Isaac Capture provides no IK for the SO-101: NVIDIA's SO-101 page leaves it to a later step.

### Step C: what our connector does

1. **IK:** LeRobot's solver turns the first seven numbers into five arm joint angles.
2. **Gripper:** `0.5` becomes a jaw angle. With 70° open and 0° closed, that is 35°.
3. **Convert:** match LeRobot's robot model to the Seeed scene (base direction, joint zeros and signs), and change units.
4. **Limit:** keep the target inside the workspace and joint ranges, and cap how fast it changes.
5. **Send:** put the six values in Seeed's UDP message, 60 times a second.

The solver itself is not custom code. The custom part is the wiring around it. A 5-joint arm cannot match every orientation, so position is followed first and orientation as closely as possible.

```
Quest ─> Isaac Capture ───> our connector ───> Isaac Sim (Seeed) ───> LeRobot dataset
         8-number action    6 joint values     moves the arm          saved episode
```

Isaac Sim then reports the **state**: where the joints really ended up. In the saved episode, `action` is the joint command we sent (not the 8-number action), `observation.state` is the simulated joints, and there are two camera images. Raw Quest input is not saved.

## 3. Why Isaac Lab needs no such code, but the Seeed project does

The same example, with two different receivers:

| | Isaac Lab SO-101 task (`IK-Abs`) | Seeed project |
|---|---|---|
| What it accepts | The 8-number action | Six joint values over UDP |
| Who solves IK | The task itself, already written by NVIDIA | Us |
| Who maps to the robot's joints | The task's robot model and action settings | Us |
| Custom code for this example | None for IK or joint mapping | IK wiring, conversion, limits, sender |
| Cameras and LeRobot recording | No | Yes |

**Isaac Lab** is a framework on top of Isaac Sim. A "task" there bundles the robot model, how to read an action and how to solve it. The code still exists; someone else has written it for that task. A new robot or task in Isaac Lab would need this set up too.

**The Seeed project** is a separate script that runs directly in Isaac Sim. It was built to follow a physical leader arm, which already reports joint angles, so it never needed IK for this path.

**Why we still choose Seeed:** we need camera images saved in LeRobot format to train a vision policy. The Isaac Lab SO-101 task does not provide that, so we accept writing the connector.

## Sources

- [Isaac Capture architecture](https://nvidia.github.io/IsaacCapture/main/overview/architecture.html)
- [SO-101 retargeters](https://nvidia.github.io/IsaacCapture/main/references/retargeting/so101.html)
- Design decisions: [design.md](../openspec/changes/add-isaac-capture-so101-teleop/design.md)
