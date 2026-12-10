import ast
import csv
import os
import time
from datetime import datetime

from src.templates.threadwithstop import ThreadWithStop
from src.utils.messages.allMessages import (
    ImuData,
    CurrentSpeed,
    CurrentSteer,
    SpeedMotor,
    SteerMotor,
)
from src.utils.messages.messageHandlerSubscriber import messageHandlerSubscriber
from src.utils.logConfig import get_logger

IMU_FIELDS = ["roll", "pitch", "yaw", "accelx", "accely", "accelz"]


class threadDataLogger(ThreadWithStop):
    """Writes the data flowing through the Gateway to CSV files (one folder per run).

    Output (runtime/temp/datalogs/<YYYYmmdd_HHMMSS>/):
        imu.csv       t_epoch, t_rel, roll, pitch, yaw, accelx, accely, accelz
        speed.csv     t_epoch, t_rel, current_speed, current_steer   (measured, from the Nucleo)
        commands.csv  t_epoch, t_rel, speed_cmd, steer_cmd           (what was commanded)

    Args:
        queueList (dictionary of multiprocessing.queues.Queue): Dictionary of queues where the ID is the type of messages.
        debugging (bool, optional): A flag for debugging. Defaults to False.
    """

    def __init__(self, queueList, debugging=False):
        self.queuesList = queueList
        self.logger = get_logger("DataLogger")
        self.debugging = debugging
        self.subscribe()
        super(threadDataLogger, self).__init__(pause=0.005)

        self._t0 = time.monotonic()
        self._lastSpeed = None
        self._lastSteer = None
        self._open_files()

    # ------------------------------------------------------------------ setup
    def subscribe(self):
        """Subscribes to the messages we want to record (FIFO: we want every sample)."""
        self.imuSubscriber = messageHandlerSubscriber(self.queuesList, ImuData, "fifo", True)
        self.speedSubscriber = messageHandlerSubscriber(self.queuesList, CurrentSpeed, "fifo", True)
        self.steerSubscriber = messageHandlerSubscriber(self.queuesList, CurrentSteer, "fifo", True)
        self.speedCmdSubscriber = messageHandlerSubscriber(self.queuesList, SpeedMotor, "fifo", True)
        self.steerCmdSubscriber = messageHandlerSubscriber(self.queuesList, SteerMotor, "fifo", True)

    def _open_files(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.outDir = os.path.join("runtime", "temp", "datalogs", stamp)
        os.makedirs(self.outDir, exist_ok=True)

        self._files = {}
        self._writers = {}
        for name, header in (
            ("imu", ["t_epoch", "t_rel"] + IMU_FIELDS),
            ("speed", ["t_epoch", "t_rel", "current_speed", "current_steer"]),
            ("commands", ["t_epoch", "t_rel", "speed_cmd", "steer_cmd"]),
        ):
            fh = open(os.path.join(self.outDir, f"{name}.csv"), "w", newline="")
            writer = csv.writer(fh)
            writer.writerow(header)
            self._files[name] = fh
            self._writers[name] = writer
        self._lastFlush = time.monotonic()
        self.logger.info(f"Logging to {self.outDir}")

    # ------------------------------------------------------------------ helpers
    def _stamp(self):
        return [round(time.time(), 4), round(time.monotonic() - self._t0, 4)]

    def _write(self, name, values):
        self._writers[name].writerow(self._stamp() + values)

    def _parse_imu(self, raw):
        """ImuData arrives as str(dict) with string values, e.g. "{'roll': '1.0', ...}"."""
        try:
            data = ast.literal_eval(raw) if isinstance(raw, str) else dict(raw)
            return [float(data[k]) for k in IMU_FIELDS]
        except Exception as e:
            self.logger.warning(f"Could not parse IMU message {raw!r} ({e})")
            return None

    @staticmethod
    def _to_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------------------------ work
    def thread_work(self):
        # drain everything that arrived since the last cycle
        while True:
            imu = self.imuSubscriber.receive()
            if imu is None:
                break
            row = self._parse_imu(imu)
            if row is not None:
                self._write("imu", row)

        while True:
            speed = self.speedSubscriber.receive()
            if speed is None:
                break
            self._lastSpeed = speed
            self._write("speed", [speed, self._lastSteer if self._lastSteer is not None else ""])

        while True:
            steer = self.steerSubscriber.receive()
            if steer is None:
                break
            self._lastSteer = steer
            self._write("speed", [self._lastSpeed if self._lastSpeed is not None else "", steer])

        while True:
            cmd = self.speedCmdSubscriber.receive()
            if cmd is None:
                break
            self._write("commands", [self._to_float(cmd), ""])

        while True:
            cmd = self.steerCmdSubscriber.receive()
            if cmd is None:
                break
            self._write("commands", ["", self._to_float(cmd)])

        # flush about once per second so a power cut loses little data
        if time.monotonic() - self._lastFlush > 1.0:
            for fh in self._files.values():
                fh.flush()
            self._lastFlush = time.monotonic()

    def stop(self):
        super(threadDataLogger, self).stop()
        for fh in self._files.values():
            try:
                fh.flush()
                fh.close()
            except Exception:
                pass
