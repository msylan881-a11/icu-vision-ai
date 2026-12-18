class HL7Adapter:
    """Placeholder. Not a working HL7 receiver or parser."""
    enabled = False

    def connect(self, endpoint: str):
        raise NotImplementedError(
            "HL7 integration is not implemented. Obtain device-specific vendor documentation first."
        )
