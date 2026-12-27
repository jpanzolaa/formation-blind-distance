"""Driver de ruedas para cada Pioneer 3-DX en la formación multiagente."""

import struct
from controller import Robot


def main():
    robot = Robot()
    timestep = int(robot.getBasicTimeStep())
    my_name = robot.getName()

    left_wheel = robot.getDevice("left wheel")
    right_wheel = robot.getDevice("right wheel")
    left_wheel.setPosition(float("inf"))
    right_wheel.setPosition(float("inf"))
    left_wheel.setVelocity(0.0)
    right_wheel.setVelocity(0.0)

    receiver = robot.getDevice("cmd_receiver")
    receiver.enable(timestep)

    while robot.step(timestep) != -1:
        while receiver.getQueueLength() > 0:
            data = receiver.getBytes()
            # Formato: 4s (nombre), d (vl_rad), d (vr_rad)
            target_name, vl, vr = struct.unpack("4sdd", data)
            target_str = target_name.decode("utf-8").rstrip("\x00")
            if target_str == my_name:
                left_wheel.setVelocity(vl)
                right_wheel.setVelocity(vr)
            receiver.nextPacket()


if __name__ == "__main__":
    main()
