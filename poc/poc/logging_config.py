import logging
import logging.config
import sys
import os
from datetime import datetime
from dotenv import load_dotenv


def setup_logging(log_level=logging.DEBUG):
    """
    Set up logging for both Scrapy, Selenium, and your own print/log statements.
    Logs go to both terminal and a log file named with the current date and timestamp.
    """
    load_dotenv()
    log_dir = os.getenv("LOG_DIR", "logs")
    os.makedirs(log_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = os.path.join(log_dir, f"{timestamp}.log")

    logging_config = {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {
            'detailed': {
                'format': '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
            },
        },
        'handlers': {
            'console': {
                'class': 'logging.StreamHandler',
                'stream': sys.stdout,
                'formatter': 'detailed'
            },
            'file': {
                'class': 'logging.FileHandler',
                'filename': log_file,
                'mode': 'a',
                'formatter': 'detailed',
                'encoding': 'utf-8'
            }
        },
        # 'loggers': {
        #     'scrapy': {
        #         'handlers': ['console', 'file'],
        #         'level': 'INFO',
        #         'propagate': False
        #     },
        #     'selenium': {
        #         'handlers': ['console', 'file'],
        #         'level': 'INFO',
        #         'propagate': False
        #     },
        #     'webdriver_manager': {
        #         'handlers': ['console', 'file'],
        #         'level': 'INFO',
        #         'propagate': False
        #     }
        # },
        'root': {
            'handlers': ['console', 'file'],
            'level': 'INFO'
        }
    }

    logging.config.dictConfig(logging_config)
    logging.debug("Logging is configured.")


generic_logger = logging.getLogger('generic_logger')
