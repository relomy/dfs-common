import logging

from dfs_common import logging as logging_module


def _fresh_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.handlers.clear()
    logger.setLevel(logging.NOTSET)
    return logger


def test_configure_logging_sets_level_from_env_and_is_idempotent(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    logger = _fresh_logger("dfs_common.tests.logging")

    configured = logging_module.configure_logging(logger=logger)
    assert configured is logger
    assert logger.level == logging.INFO
    assert len(logger.handlers) == 1
    formatter = logger.handlers[0].formatter
    assert formatter is not None
    record = logging.LogRecord(
        name="dfs_common.tests.logging",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )
    rendered = formatter.format(record)
    assert "INFO" in rendered
    assert "dfs_common.tests.logging" in rendered
    assert "hello" in rendered

    logging_module.configure_logging(logger=logger)
    assert len(logger.handlers) == 1


def test_configure_logging_defaults_to_debug_for_invalid_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "NOT_A_LEVEL")
    logger = _fresh_logger("dfs_common.tests.logging.invalid")

    logging_module.configure_logging(logger=logger)
    assert logger.level == logging.DEBUG


def test_configure_logging_squelches_noisy_library_debug_logs(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    logger = _fresh_logger("dfs_common.tests.logging.noisy")
    logging.getLogger("googleapiclient.discovery").setLevel(logging.DEBUG)
    logging.getLogger("urllib3").setLevel(logging.DEBUG)

    logging_module.configure_logging(logger=logger)

    assert logging.getLogger("googleapiclient.discovery").level == logging.INFO
    assert logging.getLogger("urllib3").level == logging.INFO
