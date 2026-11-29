import os
import subprocess

from ament_index_python.packages import get_package_share_directory


from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, DeclareLaunchArgument, RegisterEventHandler, OpaqueFunction
from launch.event_handlers import OnShutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression

from launch_ros.actions import Node



def generate_launch_description():


    # Include the robot_state_publisher launch file, provided by our own package. Force sim time to be enabled
    # !!! MAKE SURE YOU SET THE PACKAGE NAME CORRECTLY !!!

    package_name='my_bot' #<--- CHANGE ME

    rsp = IncludeLaunchDescription(
                PythonLaunchDescriptionSource([os.path.join(
                    get_package_share_directory(package_name),'launch','rsp.launch.py'
                )]), launch_arguments={'use_sim_time': 'true'}.items()
    )
    
    world = LaunchConfiguration('world')

    world_arg = DeclareLaunchArgument(
        'world',
        default_value="empty.sdf",
        description='World to load'
        )
    
    gui = LaunchConfiguration('gui')

    gui_arg = DeclareLaunchArgument(
            'gui',
            default_value='true',
            description='Launch gazebo gui (true) or run headless server only (false)'
            )

    # '-s' tells gz sim to run the server only (no GUI)
    server_only_flag = PythonExpression(["'' if '", gui, "'.lower() == 'true' else '-s '"])

    # Include the Gazebo launch file, provided by the ros_gz_sim package
    #
    gazebo = IncludeLaunchDescription(
                PythonLaunchDescriptionSource([os.path.join(
                    get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')]),
                    launch_arguments={'gz_args': ['-r -v4 ', server_only_flag, world], 'on_exit_shutdown': 'true'}.items()
             )

    # Run the spawner node from the ros_gz_sim package. The entity name doesn't really matter if you only have a single robot.
    spawn_entity = Node(package='ros_gz_sim', executable='create',
                        arguments=['-topic', 'robot_description',
                                   '-name', 'my_bot',
                                   '-z', '0.1'],
                        output='screen')

    # Launch the ROS-Gazebo bridge for normal topics
    bridge_params = os.path.join(get_package_share_directory(package_name),'config','gz_bridge.yaml')
    ros_gz_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            '--ros-args',
            '-p',
            f'config_file:={bridge_params}',
        ]
    )

    ros_gz_image_bridge = Node(
        package="ros_gz_image",
        executable="image_bridge",
        arguments=["/camera/image", "/camera/depth_image"]
    )

    # Separate bridge for the camera point cloud: Gazebo labels it camera_link_optical,
    # but its points are X-forward, so relabel it as camera_link
    camera_points_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        name="camera_points_bridge",
        arguments=["/camera/points@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked"],
        parameters=[{"override_frame_id": "camera_link"}],
    )

    diff_drive_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "diff_cont",
            '--controller-ros-args',
            '-r /diff_cont/cmd_vel:=/cmd_vel'
        ],
    )

    joint_broad_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["joint_broad"],
    )

    twist_mux_config = os.path.join(get_package_share_directory(package_name), 'config', 'twist_mux.yaml')
    
    twist_mux = Node(
        package='twist_mux',
        executable='twist_mux',
        output='screen',
        remappings={('/cmd_vel_out', '/cmd_vel')},
        parameters=[
            {'use_sim_time': True},
            twist_mux_config])

    # Converts Foxglove's Twist (unstamped) to TwistStamped for twist_mux
    twist_stamper = Node(
        package='twist_stamper',
        executable='twist_stamper',
        parameters=[{'use_sim_time': True, 'frame_id': 'base_link'}],
        remappings=[('cmd_vel_in', '/cmd_vel_foxglove'),
                    ('cmd_vel_out', '/cmd_vel_ipad')],)

    # Gazebo can deadlock while shutting down (rendering sensors), and since launch only signals the
    # `sh -c ruby gz sim` wrapper, the real server gets orphaned and keeps publishing clock/tf.
    # On shutdown, start a detached watchdog that gives Gazebo 5 s to exit gracefully, then SIGKILLs it.
    # The [g] pattern stops pkill from matching the watchdog's own command line.
    def _kill_gazebo_watchdog(context):
        subprocess.Popen(['sh', '-c', 'sleep 5; pkill -9 -f "[g]z sim"'],
                         start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return []

    gazebo_cleanup = RegisterEventHandler(
        OnShutdown(on_shutdown=[OpaqueFunction(function=_kill_gazebo_watchdog)]))

    # Launch them all!
    return LaunchDescription([
        gazebo_cleanup,
        rsp,
        world_arg,
        gui_arg,
        gazebo,
        spawn_entity,
        ros_gz_bridge,
        ros_gz_image_bridge,
        camera_points_bridge,
        diff_drive_spawner,
        joint_broad_spawner,
        twist_mux,
        twist_stamper
    ])