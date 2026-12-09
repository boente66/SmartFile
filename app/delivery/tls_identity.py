"""Validação da identidade de instalação em certificados TLS verificados.

Estas funções não estabelecem conexões; o chamador deve usar um SSLContext com
verificação obrigatória da cadeia antes de consultar o certificado do peer.
"""
from __future__ import annotations

import re
import ssl

INSTANCE_URI_PREFIX = "urn:smartfile:instance:"
_INSTANCE_ID = re.compile(r"SF-[A-Za-z0-9][A-Za-z0-9._:-]{0,76}\Z")


def verified_peer_instance(connection: ssl.SSLSocket) -> str:
    """Extrai uma identidade única do SAN de um peer autenticado por TLS."""
    context = connection.context
    if context.verify_mode != ssl.CERT_REQUIRED:
        raise ValueError("A verificação do certificado do peer é obrigatória.")
    certificate = connection.getpeercert()
    if not certificate:
        raise ValueError("Certificado de instalação ausente.")
    identities = [
        value[len(INSTANCE_URI_PREFIX):]
        for kind, value in certificate.get("subjectAltName", ())
        if kind == "URI" and value.startswith(INSTANCE_URI_PREFIX)
    ]
    if len(identities) != 1 or not _INSTANCE_ID.fullmatch(identities[0]):
        raise ValueError("Identidade de instalação inválida no certificado.")
    return identities[0]
