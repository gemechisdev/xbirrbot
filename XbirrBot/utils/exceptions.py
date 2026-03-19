class AssistantErr(Exception):
    """Generic bot error raised for expected assistant failures.

    Raise this instead of a plain Exception when the error is a known,
    handleable bot condition (e.g. missing config, unsupported command).
    Callers should catch ``AssistantErr`` specifically so that unexpected
    exceptions (programming errors) still propagate normally.

    Example::

        if not config.TOKEN:
            raise AssistantErr("TOKEN is not set in config.")
    """

    def __init__(self, errr: str):
        super().__init__(errr)
