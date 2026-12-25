"""Google's SafeSearch (Cloud Vision) for the profile pictures: refuses clear nudity and violence. `accounts/avatars.py` decides how often it is asked (never beyond the free checks).

Needs the Cloud Vision API switched on in the project of the service account (`gcloud services enable vision.googleapis.com`); the login is the one of Cloud Run.
"""
import base64
from typing import Optional

URL = "https://vision.googleapis.com/v1/images:annotate"
REFUSED = {"adult": ("LIKELY", "VERY_LIKELY"), "violence": ("LIKELY", "VERY_LIKELY"), "racy": ("VERY_LIKELY",)}          # (racy alone is strict: a beach photo is fine)


def verdict(answer: dict) -> Optional[bool]:
    """True = fine, False = refused, None = Google gave no rating."""
    found = ((answer.get("responses") or [{}])[0]).get("safeSearchAnnotation")
    if not found:
        return None
    return not any(found.get(kind) in levels for kind, levels in REFUSED.items())


class SafeSearch:
    def __init__(self):
        self._session = None

    def __call__(self, data: bytes) -> Optional[bool]:
        if self._session is None:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession
            self._session = AuthorizedSession(google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])[0], max_refresh_attempts=1)
        body = {"requests": [{"image": {"content": base64.b64encode(data).decode()}, "features": [{"type": "SAFE_SEARCH_DETECTION"}]}]}
        r = self._session.post(URL, json=body, timeout=10)
        r.raise_for_status()
        return verdict(r.json())
