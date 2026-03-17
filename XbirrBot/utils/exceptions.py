class AssistantErr(Exception):
    """Generic bot error."""

    def __init__(self, errr: str):
        super().__init__(errr)
