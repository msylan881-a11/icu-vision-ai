class FHIRAdapter:
    """Placeholder. Not a working FHIR client."""
    enabled = False

    def connect(self, base_url: str):
        raise NotImplementedError(
            "FHIR integration is not implemented. Configure a validated test server and profile first."
        )
