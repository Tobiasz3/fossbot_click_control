import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Image
from geometry_msgs.msg import Twist
from cv_bridge import CvBridge


class ClickControlNode(Node):
    def __init__(self):
        super().__init__('click_control_node')

        # Parametry
        self.declare_parameter('image_topic', '/camera/image_raw')
        self.declare_parameter('cmd_vel_topic', '/cmd_vel')
        self.declare_parameter('linear_speed', 0.2)

        image_topic = self.get_parameter('image_topic').get_parameter_value().string_value
        cmd_vel_topic = self.get_parameter('cmd_vel_topic').get_parameter_value().string_value
        self.linear_speed = self.get_parameter('linear_speed').get_parameter_value().double_value

        # Stan
        self.bridge = CvBridge()
        self.frame = None          # ostatnia klatka z kamery
        self.linear_x = 0.0        # aktualna komenda prędkości
        self.state = 'STOP'
        self.window_shown = False

        # Subskrypcja kamery i publikacja na /cmd_vel
        self.create_subscription(Image, image_topic, self.image_callback, 10)
        self.cmd_pub = self.create_publisher(Twist, cmd_vel_topic, 10)

        # Okno OpenCV z obsługą myszy
        self.window_name = 'FOSSBot - click control'
        cv2.namedWindow(self.window_name)
        cv2.setMouseCallback(self.window_name, self.mouse_callback)

        # Komenda 10Hz i aktualizacja okna 33z
        self.create_timer(0.1, self.publish_cmd)
        self.create_timer(0.03, self.update_window)

        self.get_logger().info(f'Subskrybuję {image_topic}, publikuję na {cmd_vel_topic}')

    def image_callback(self, msg):
        # Konwersja ROS Image na OpenCV
        self.frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')

    def mouse_callback(self, event, x, y, flags, param):
        # Kliknięcie lewym przyciskiem myszy
        if event != cv2.EVENT_LBUTTONDOWN or self.frame is None:
            return

        center = self.frame.shape[0] / 2

        # Nad środkiem - do przodu, pod środkiem - do tyłu
        if y < center:
            self.linear_x = self.linear_speed
            self.state = 'FORWARD'
        else:
            self.linear_x = -self.linear_speed
            self.state = 'BACKWARD'

        self.get_logger().info(f'Klik (x={x}, y={y}) -> {self.state}')

    # Wysyłanie poleceń do robota
    def publish_cmd(self):
        msg = Twist()
        msg.linear.x = self.linear_x
        self.cmd_pub.publish(msg)

    #Zatrzymanie po wyłączeniu
    def stop_robot(self):
        self.linear_x = 0.0
        self.cmd_pub.publish(Twist())

    def update_window(self):
        # Zamknięcie okna x kończy działanie node'a
        if self.window_shown and cv2.getWindowProperty(self.window_name, cv2.WND_PROP_VISIBLE) < 1:
            self.get_logger().info('Okno zamknięte - zatrzymuję robota')
            raise SystemExit

        if self.frame is None:
            img = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(img, 'Czekam na obraz z kamery...', (40, 240),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        else:
            img = self.frame

        cv2.imshow(self.window_name, img)
        cv2.waitKey(1)
        self.window_shown = True


def main(args=None):
    # Wyłączamy domyślną obsługę Ctrl+C, żeby po jej wciśnięciu dało się jeszcze wysłać zerowy Twist
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    node = ClickControlNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        node.stop_robot()
        cv2.destroyAllWindows()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()