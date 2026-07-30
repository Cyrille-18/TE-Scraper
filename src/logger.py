"""Centralized logger factory used across the project."""
import logging

def get_logger(name: str) -> logging.Logger:

    """Return a configured logger for the given module name.

    Ensures handlers are only attached once per logger name, even if
    this function is called multiple times (e.g. across module imports).

    Parameters
    ----------
    name : str
        Usually `__name__` of the calling module.

    Returns
    -------
    logging.Logger
        A logger with a stream handler and a consistent timestamped format.
    """

    logger = logging.getLogger(name)

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        
    return logger