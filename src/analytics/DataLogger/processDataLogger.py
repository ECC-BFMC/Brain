if __name__ == "__main__":
    import sys
    sys.path.insert(0, "../../..")

from src.templates.workerprocess import WorkerProcess
from src.analytics.DataLogger.threads.threadDataLogger import threadDataLogger
from src.utils.logConfig import get_logger


class processDataLogger(WorkerProcess):
    # Team component: records IMU, speed, steering and drive commands to CSV files.

    # Args:
    #     queueList (dictionary of multiprocessing.queues.Queue): Dictionary of queues where the ID is the type of messages.
    #     ready_event (multiprocessing.Event, optional): Set when the threads are started.
    #     debugging (bool, optional): A flag for debugging. Defaults to False.
    # 

    def __init__(self, queueList, ready_event=None, debugging=False):
        self.queuesList = queueList
        self.logger = get_logger("DataLogger")
        self.debugging = debugging
        super(processDataLogger, self).__init__(self.queuesList, ready_event)

    def state_change_handler(self):
        pass

    def process_work(self):
        pass

    def _init_threads(self):
        # Create the DataLogger thread and add it to the list of threads.
        dataLoggerTh = threadDataLogger(self.queuesList, self.debugging)
        self.threads.append(dataLoggerTh)
