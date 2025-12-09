#!/usr/bin/env python3
"""
Auto Waypoint Generator Node

Automatically creates labeled waypoints (Point_A, Point_B, etc.) during SLAM mapping.
Creates waypoints based on time elapsed OR distance traveled (hybrid approach).

Author: Wraith Robot Team
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
import yaml
import math
import os


class AutoWaypointGenerator(Node):
    """
    Automatically generate waypoints during SLAM mapping.

    Strategy:
    - Create waypoint every X seconds OR Y meters traveled (whichever comes first)
    - Prevents duplicate waypoints at same location (minimum distance check)
    - Auto-saves to YAML file when node is shutdown
    """

    def __init__(self):
        super().__init__('auto_waypoint_generator')

        # Declare parameters with defaults
        self.declare_parameter('waypoint_interval_time', 15.0)      # seconds
        self.declare_parameter('waypoint_interval_distance', 2.5)   # meters
        self.declare_parameter('min_distance_between_waypoints', 0.5)  # meters
        self.declare_parameter('map_name', 'auto_generated_map')
        self.declare_parameter('output_directory', '/home/zaid/slam_maps')

        # Get parameters
        self.waypoint_interval_time = self.get_parameter('waypoint_interval_time').value
        self.waypoint_interval_distance = self.get_parameter('waypoint_interval_distance').value
        self.min_distance = self.get_parameter('min_distance_between_waypoints').value
        self.map_name = self.get_parameter('map_name').value
        self.output_dir = self.get_parameter('output_directory').value

        # State tracking
        self.waypoint_counter = 0
        self.last_waypoint_time = self.get_clock().now()
        self.last_waypoint_pose = None
        self.current_pose = None
        self.waypoints = []

        # Subscribe to robot pose (try multiple possible topics)
        # SLAM Toolbox publishes pose on /pose topic
        self.pose_sub = self.create_subscription(
            PoseWithCovarianceStamped,
            '/pose',
            self.pose_callback,
            10
        )

        # Backup: also try filtered odometry
        self.odom_sub = self.create_subscription(
            PoseWithCovarianceStamped,
            '/odometry/filtered',
            self.odom_callback,
            10
        )

        # Timer to check if waypoint should be created (every 1 second)
        self.timer = self.create_timer(1.0, self.check_should_create_waypoint)

        self.get_logger().info("=" * 60)
        self.get_logger().info("Auto-Waypoint Generator Started")
        self.get_logger().info("=" * 60)
        self.get_logger().info(f"Interval: {self.waypoint_interval_time}s OR {self.waypoint_interval_distance}m")
        self.get_logger().info(f"Min distance between waypoints: {self.min_distance}m")
        self.get_logger().info(f"Map name: {self.map_name}")
        self.get_logger().info(f"Output directory: {self.output_dir}")
        self.get_logger().info("=" * 60)

    def pose_callback(self, msg):
        """Update current robot position from SLAM pose"""
        self.current_pose = msg.pose.pose

    def odom_callback(self, msg):
        """Backup: update from filtered odometry if SLAM pose not available"""
        if self.current_pose is None:
            self.current_pose = msg.pose.pose

    def check_should_create_waypoint(self):
        """
        Called every second to check if a new waypoint should be created.

        Creates waypoint if:
        1. Time elapsed >= interval_time OR distance traveled >= interval_distance
        2. AND minimum distance from last waypoint is satisfied
        """

        if self.current_pose is None:
            return  # No position data yet

        # Calculate time since last waypoint
        current_time = self.get_clock().now()
        time_elapsed = (current_time - self.last_waypoint_time).nanoseconds / 1e9

        # Calculate distance since last waypoint
        if self.last_waypoint_pose:
            distance_traveled = self.calculate_distance(
                self.current_pose,
                self.last_waypoint_pose
            )
        else:
            # First waypoint - always create
            distance_traveled = 999.0

        # Check if minimum distance requirement is met
        if self.last_waypoint_pose and distance_traveled < self.min_distance:
            # Robot hasn't moved enough - don't create duplicate
            return

        # Determine if waypoint should be created
        should_create = False
        reason = ""

        if time_elapsed >= self.waypoint_interval_time:
            should_create = True
            reason = f"{time_elapsed:.1f}s elapsed"

        if distance_traveled >= self.waypoint_interval_distance:
            should_create = True
            reason = f"{distance_traveled:.1f}m traveled"

        if should_create:
            self.create_waypoint(reason)

    def create_waypoint(self, reason):
        """
        Save current location as a labeled waypoint.

        Args:
            reason: String explaining why waypoint was created
        """

        # Generate label (A, B, C, ... Z, AA, AB, ...)
        label = self.generate_label(self.waypoint_counter)

        # Get orientation (yaw angle)
        theta = self.get_yaw_from_quaternion(self.current_pose.orientation)

        # Get current timestamp
        current_time = self.get_clock().now()

        waypoint = {
            'label': label,
            'x': float(self.current_pose.position.x),
            'y': float(self.current_pose.position.y),
            'theta': float(theta),
            'timestamp': current_time.to_msg().sec
        }

        self.waypoints.append(waypoint)
        self.waypoint_counter += 1

        # Update tracking
        self.last_waypoint_time = self.get_clock().now()
        self.last_waypoint_pose = self.current_pose

        self.get_logger().info(
            f"✓ Created {label} at ({waypoint['x']:.2f}, {waypoint['y']:.2f}, {waypoint['theta']:.2f}) "
            f"[{reason}]"
        )

    def generate_label(self, index):
        """
        Generate label from index: 0->Point_A, 1->Point_B, ..., 26->Point_AA

        Args:
            index: Integer index

        Returns:
            Label string like "Point_A", "Point_B", etc.
        """
        if index < 26:
            return f"Point_{chr(65 + index)}"  # A-Z
        else:
            # For >26 waypoints: AA, AB, AC, ...
            first = chr(65 + (index // 26) - 1)
            second = chr(65 + (index % 26))
            return f"Point_{first}{second}"

    def calculate_distance(self, pose1, pose2):
        """
        Calculate 2D Euclidean distance between two poses.

        Args:
            pose1, pose2: Pose objects with position.x and position.y

        Returns:
            Distance in meters
        """
        dx = pose1.position.x - pose2.position.x
        dy = pose1.position.y - pose2.position.y
        return math.sqrt(dx**2 + dy**2)

    def get_yaw_from_quaternion(self, q):
        """
        Convert quaternion to yaw angle (rotation around Z-axis).

        Args:
            q: Quaternion with x, y, z, w components

        Returns:
            Yaw angle in radians
        """
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        return math.atan2(siny_cosp, cosy_cosp)

    def save_waypoints(self):
        """
        Save waypoints to YAML file in the output directory.
        Called automatically on node shutdown.
        """

        if len(self.waypoints) == 0:
            self.get_logger().warn("No waypoints to save!")
            return

        # Ensure output directory exists
        os.makedirs(self.output_dir, exist_ok=True)

        filename = os.path.join(self.output_dir, f"{self.map_name}_waypoints.yaml")

        data = {
            'map_name': self.map_name,
            'map_file': os.path.join(self.output_dir, f"{self.map_name}.yaml"),
            'generation_mode': 'automatic_time_distance',
            'interval_time_seconds': self.waypoint_interval_time,
            'interval_distance_meters': self.waypoint_interval_distance,
            'min_distance_meters': self.min_distance,
            'total_waypoints': len(self.waypoints),
            'waypoints': self.waypoints
        }

        try:
            with open(filename, 'w') as f:
                yaml.dump(data, f, default_flow_style=False, sort_keys=False)

            self.get_logger().info("=" * 60)
            self.get_logger().info(f"✓ Saved {len(self.waypoints)} waypoints to:")
            self.get_logger().info(f"  {filename}")
            self.get_logger().info("=" * 60)
            self.get_logger().info("Waypoint labels:")
            for wp in self.waypoints:
                self.get_logger().info(f"  {wp['label']}: ({wp['x']:.2f}, {wp['y']:.2f})")
            self.get_logger().info("=" * 60)

        except Exception as e:
            self.get_logger().error(f"Failed to save waypoints: {e}")

    def destroy_node(self):
        """Override to save waypoints before shutting down"""
        self.save_waypoints()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = AutoWaypointGenerator()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down, saving waypoints...")
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
