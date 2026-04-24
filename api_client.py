class SnipeITApiClient:
    """
    Placeholder / interface for future real API integration.
    """

    def __init__(self, base_url=None, api_key=None):
        self.base_url = base_url
        self.api_key = api_key

    def is_configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def upload_assets(self, df):
        if not self.is_configured():
            raise RuntimeError("Snipe-IT API är inte konfigurerat ännu.")
        raise NotImplementedError("Riktig API-uppladdning är inte implementerad i denna version.")