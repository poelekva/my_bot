# my_bot: a differential-drive robot in ROS 2 Jazzy and Gazebo

A mobile robot I'm building and simulating in **ROS 2 Jazzy** and **Gazebo Sim (Harmonic)**. It currently runs in simulation with:

- a URDF/xacro robot model
- `ros2_control`-based wheel control
- lidar and RGB-D camera sensors
- SLAM mapping with `slam_toolbox`
- autonomous navigation with **Nav2**
- multi-source teleoperation, including wireless control from an iPad over Foxglove

The project started from the [Articulated Robotics](https://articulatedrobotics.xyz/) `my_bot` template, which provided the package skeleton. Everything listed below I set up, configured and debugged myself, and the commit history shows how it was built step by step.

## Demo

**SLAM mapping with `slam_toolbox`:** the robot builds an occupancy-grid map of the obstacle world from its lidar scans (2× speed).

![SLAM mapping demo](docs/media/slam_mapping_demo.gif)

**Autonomous navigation with Nav2:** given a goal in RViz, the robot plans a path through the inflated costmap and drives around the obstacles (2× speed).

![Nav2 navigation demo](docs/media/nav2_demo.gif)

---

## Highlights

| Area | What's implemented |
|---|---|
| **Robot modelling** | Modular xacro description (`description/`): chassis, two driven wheels and a caster, with collision geometry and inertia macros so the physics behaves sensibly. Separate `base_link` / `base_footprint` frames for Nav2. |
| **Simulation** | Gazebo Sim launched through `ros_gz_sim`, a configurable world (`world:=`) and a headless mode (`gui:=false`). Includes a custom obstacle world (`worlds/obstacles.world.sdf`). |
| **ROS ↔ Gazebo bridging** | `ros_gz_bridge` configured in YAML for clock, cmd_vel, odom, TF, joint states, scan and camera info. `ros_gz_image` handles image streams. |
| **Control** | `ros2_control` with `gz_ros2_control` as the hardware interface, running a `diff_drive_controller` and a `joint_state_broadcaster`. An earlier version used the plain Gazebo DiffDrive plugin, which is kept in `gazebo_control.xacro` for comparison. |
| **Sensors** | 360° GPU lidar (`/scan`, 10 Hz, 12 m range) and an RGB-D camera (`/camera/image`, `/camera/depth_image`, `/camera/points`) with a correct optical frame convention. |
| **SLAM** | `slam_toolbox` online async with a tuned parameter file. It supports both *mapping* and *localization* against a serialized map. |
| **Navigation** | Nav2 with the MPPI controller, the NavFn global planner, voxel and obstacle costmap layers, a velocity smoother and a collision monitor. |
| **Command arbitration** | `twist_mux` merges keyboard (priority 90), Nav2 (70) and iPad (50) inputs, so a human can always override the autonomy stack. |
| **Remote teleop** | A Foxglove bridge over TLS (`wss://`) lets an iPad drive the robot and view its sensors wirelessly. `twist_stamper` converts Foxglove's `Twist` into `TwistStamped`. See [FOXGLOVE_IPAD.md](FOXGLOVE_IPAD.md). |

## System overview

```
 keyboard ─► /cmd_vel_keyboard ─┐
                                │
 Nav2 ─► smoother ─► collision ─┼─► twist_mux ─► /cmd_vel ─► diff_drive_controller ─► Gazebo
          monitor ─► /cmd_vel_nav_out                         (ros2_control)          │
                                │                                                     │
 iPad (Foxglove) ─► twist_stamper ─► /cmd_vel_ipad                                    │
                                                                                      ▼
            slam_toolbox ◄── /scan, /odom, /tf ◄────────── ros_gz_bridge ◄──── lidar / camera / odom
                 │
                 └─► /map ─► Nav2 costmaps
```

## Problems I solved along the way

These are a few of the less obvious issues I ran into and fixed:

- **Orphaned Gazebo processes on shutdown.** `ros2 launch` only signals the `gz sim` wrapper, so the real server could stay alive and keep publishing `/clock` and `/tf`, which broke the next run. I added an `OnShutdown` handler that starts a detached watchdog to kill a hung Gazebo after a grace period (`launch/launch_sim.launch.py`).
- **Point cloud in the wrong frame.** Gazebo stamps the RGB-D point cloud with the optical frame, but the points are actually X-forward. I gave the cloud its own bridge and used `override_frame_id` so it lines up correctly in RViz and the costmaps.
- **Stamped vs. unstamped velocity commands.** Jazzy-era controllers and Nav2 expect `TwistStamped`, while Foxglove's teleop panel publishes `Twist`. I made the whole pipeline consistently stamped (`use_stamped`, `enable_stamped_cmd_vel`) and stamp the Foxglove input at the edge.
- **Safe human override.** I routed Nav2's output through the collision monitor and then into `twist_mux` with a lower priority than manual control, instead of letting Nav2 publish straight to `/cmd_vel`.

## Running it

**Requirements:** Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic.

```bash
# Dependencies
sudo apt install ros-jazzy-ros-gz ros-jazzy-gz-ros2-control ros-jazzy-ros2-controllers \
  ros-jazzy-twist-mux ros-jazzy-twist-stamper ros-jazzy-slam-toolbox ros-jazzy-navigation2 \
  ros-jazzy-nav2-bringup ros-jazzy-xacro

# Build
mkdir -p ~/dev_ws/src && cd ~/dev_ws/src
git clone https://github.com/poelekva/my_bot.git
cd ~/dev_ws && colcon build --symlink-install
source install/setup.bash
```

Start the simulation in the obstacle world:

```bash
ros2 launch my_bot launch_sim.launch.py world:=$(ros2 pkg prefix my_bot)/share/my_bot/worlds/obstacles.world.sdf
```

Run each of the following in its own sourced terminal. Use **either** option A **or** option B for localization, never both, because each of them publishes the `map → odom` transform.

```bash
# Drive manually (optional, always overrides Nav2)
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args \
  -p stamped:=true -r cmd_vel:=cmd_vel_keyboard

# Visualisation (set Fixed Frame to "map")
rviz2 -d $(ros2 pkg prefix my_bot)/share/my_bot/config/drive_bot.rviz
```

**Option A: build a map with SLAM while navigating**

```bash
ros2 launch my_bot online_async_launch.py use_sim_time:=true \
  slam_params_file:=$(ros2 pkg prefix my_bot)/share/my_bot/config/mapper_params_online_async.yaml
ros2 launch my_bot navigation_launch.py use_sim_time:=true
```

To save the map for option B:

```bash
ros2 run nav2_map_server map_saver_cli -f ~/dev_ws/src/my_bot/maps/my_map_save
```

**Option B: navigate in a saved map with AMCL**

```bash
ros2 launch my_bot localization_launch.py use_sim_time:=true \
  map:=$(ros2 pkg prefix my_bot)/share/my_bot/maps/my_map_save.yaml
ros2 launch my_bot navigation_launch.py use_sim_time:=true
```

AMCL only starts publishing once it knows where the robot is. In RViz, click **2D Pose Estimate** and drag an arrow at the robot's position in the map.

Then set a **Nav2 Goal** in RViz and the robot will plan and drive there around the obstacles.

## Repository layout

```
config/       Controller, bridge, twist_mux, SLAM and Nav2 parameters + RViz config
docs/media/   Demo GIFs used in this README
maps/         Saved occupancy-grid map of the obstacle world (for AMCL)
description/  Robot URDF/xacro (core, ros2_control, lidar, camera, depth camera)
launch/       Simulation, robot_state_publisher, SLAM, Nav2 and USB camera launch files
worlds/       Gazebo worlds
```

## Tech stack

ROS 2 Jazzy · Gazebo Sim Harmonic · ros2_control · Nav2 · slam_toolbox · twist_mux · Foxglove · Python launch files · URDF/xacro

## License

Apache 2.0, see [LICENSE.md](LICENSE.md).
