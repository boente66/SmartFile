import ssl
from types import SimpleNamespace

import pytest

from app.delivery.tls_identity import verified_peer_instance


def peer(sans, verify_mode=ssl.CERT_REQUIRED):
    return SimpleNamespace(
        context=SimpleNamespace(verify_mode=verify_mode),
        getpeercert=lambda: {"subjectAltName": sans},
    )


def test_extracts_single_instance_identity_from_verified_certificate():
    assert verified_peer_instance(peer((("URI", "urn:smartfile:instance:SF-123"),))) == "SF-123"


@pytest.mark.parametrize("sans", [
    (),
    (("DNS", "SF-123"),),
    (("URI", "urn:smartfile:instance:SF-123"), ("URI", "urn:smartfile:instance:SF-456")),
    (("URI", "urn:smartfile:instance:../../secret"),),
])
def test_rejects_missing_ambiguous_or_invalid_identity(sans):
    with pytest.raises(ValueError):
        verified_peer_instance(peer(sans))


def test_rejects_context_without_required_certificate_verification():
    with pytest.raises(ValueError):
        verified_peer_instance(peer((("URI", "urn:smartfile:instance:SF-123"),), ssl.CERT_NONE))
