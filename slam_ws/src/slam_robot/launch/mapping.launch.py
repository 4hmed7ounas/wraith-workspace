from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from launch.substitutions import PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare
from ament_index_python.packages import get_package_share_directory
import os

def generate_launch_description():
    pkg_share = get_package_share_directory('slam_robot')
    urdf_file = os.path.join(pkg_share, 'urdf', 'robot.urdf')

    # Read URDF
    with open(urdf_file, 'r') as f:
        robot_desc = f.read()

    # Robot State Publisher
    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='robot_state_publisher',
        output='screen',
        parameters=[{'robot_description': robot_desc}]
    )

    # RPLidar
    rplidar_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource([
            PathJoinSubstitution([
                FindPackageShare('slam_robot'),
                'launch',
                'rplidar.launch.py'
            ])
        ])
    )

    # Motor Controller
    motor_controller = Node(
        package='slam_robot',
        executable='motor_controller',
        name='motor_controller',
        output='screen'
    )

    # Odometry Publisher
    odometry_publisher = Node(
        package='slam_robot',
        executable='odometry_publisher',
        name='odometry_publisher',
        output='screen'
    )

    # IMU Publisher
    imu_publisher = Node(
        package='slam_robot',
        executable='imu_publisher',
        name='imu_publisher',
        output='screen'
    )

    # IMU Filter (for orientation estimation)
    imu_filter = Node(
        package='imu_filter_madgwick',
        executable='imu_filter_madgwick_node',
        name='imu_filter',
        parameters=[{
            'use_mag': False,
            'publish_tf': False,
            'world_frame': 'enu',
            'fixed_frame': 'odom'
        }],
        remappings=[
            ('imu/data_raw', 'imu/data_raw'),
            ('imu/data', 'imu/data')
        ],
        output='screen'
    )

    # Robot Localization (EKF) - fuses odometry and IMU
    ekf_node = Node(
        package='robot_localization',
        executable='ekf_node',
        name='ekf_filter_node',
        output='screen',
        parameters=[{
            'frequency': 30.0,
            'two_d_mode': True,
            'publish_tf': True,
            'map_frame': 'map',
            'odom_frame': 'odom',
            'base_link_frame': 'base_footprint',
            'world_frame': 'odom',

            'odom0': 'odom',
            'odom0_config': [
                True,  True,  False,  # x, y, z
                False, False, True,   # roll, pitch, yaw
                True,  True,  False,  # vx, vy, vz
                False, False, True,   # vroll, vpitch, vyaw
                False, False, False   # ax, ay, az
            ],

            'imu0': 'imu/data',
            'imu0_config': [
                False, False, False,  # x, y, z
                False, False, True,   # roll, pitch, yaw
                False, False, False,  # vx, vy, vz
                False, False, True,   # vroll, vpitch, vyaw
                False, False, False   # ax, ay, az
            ],
            'imu0_differential': False,
            'imu0_relative': False,
        }]
    )

    # Obstacle Avoidance (Random Exploration)
    obstacle_avoidance = Node(
        package='slam_robot',
        executable='obstacle_avoidance',
        name='obstacle_avoidance',
        output='screen'
    )

    # SLAM Toolbox
    slam_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource([
            PathJoinSubstitution([
                FindPackageShare('slam_robot'),
                'launch',
                'slam_toolbox.launch.py'
            ])
        ])
    )

    ld = LaunchDescription()

    # Add all nodes
    ld.add_action(robot_state_publisher)
    ld.add_action(rplidar_launch)
    ld.add_action(motor_controller)
    ld.add_action(odometry_publisher)
    ld.add_action(imu_publisher)
    ld.add_action(imu_filter)
    ld.add_action(ekf_node)
    ld.add_action(obstacle_avoidance)
    ld.add_action(slam_launch)

    return ld
