# SPDX-License-Identifier: GPL-3.0-only
"""ROS 2 side of the Q1: denoised microphone topic and the factory assistant switch."""

import threading

import rclpy
from aimdk_msgs.msg import RecResult
from aimdk_msgs.srv import SetVoiceCutoff
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions

MIC_TOPIC = '/aima/agent/rec_result'
CUTOFF_SERVICE = '/aima/agent/speech/cutoff'  # the SDK's overview table shows another name
ANSWER_TIMEOUT = 2.0  # s


class Robot:
    def __init__(self):
        # rclpy's own SIGINT handler would shut ROS down before the factory assistant
        # is switched back on.
        rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
        self.node = Node('q1_voice')
        self.log = self.node.get_logger()
        self.cutoff = self.node.create_client(SetVoiceCutoff, CUTOFF_SERVICE)
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        threading.Thread(target=self.executor.spin, daemon=True).start()

    def listen(self, hear):
        self.node.create_subscription(RecResult, MIC_TOPIC, lambda msg: hear(bytes(msg.pcm)),
                                      qos_profile_sensor_data)

    def silence_factory_assistant(self):
        """Stop wake word, recognition and replies. Denoised audio keeps flowing."""
        self._set_cutoff(SetVoiceCutoff.Request.MASK_REC)

    def restore_factory_assistant(self):
        self._set_cutoff(SetVoiceCutoff.Request.MASK_ALL)

    def _set_cutoff(self, mask, attempts=3):
        if not self.cutoff.wait_for_service(timeout_sec=5.0):
            raise RuntimeError(f'{CUTOFF_SERVICE} is unavailable. '
                               'It needs firmware 1.2.2.7 or later.')
        # The SDK warns that the first request of a new client can get lost.
        for _ in range(attempts):
            done = threading.Event()
            future = self.cutoff.call_async(SetVoiceCutoff.Request(mask=mask, rules=[]))
            future.add_done_callback(lambda _: done.set())
            if not done.wait(ANSWER_TIMEOUT):
                self.cutoff.remove_pending_request(future)
                continue
            header = future.result().header
            if header.header.code != 0 or header.status.value != header.status.SUCCESS:
                raise RuntimeError(f'The Q1 refused voice cutoff {mask}: {header.message}')
            return
        raise RuntimeError(f'{CUTOFF_SERVICE} did not answer')

    def close(self):
        self.executor.shutdown()
        self.node.destroy_node()
        rclpy.try_shutdown()
