"""Contextos mTLS construídos a partir de credenciais provisionadas externamente."""
from __future__ import annotations

import ssl
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class TLSFiles:
    certificate: Path
    private_key: Path
    trust_bundle: Path
    revocation_list: Path


def _trust(context: ssl.SSLContext, files: TLSFiles) -> None:
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(files.certificate), str(files.private_key))
    context.load_verify_locations(cafile=str(files.trust_bundle))
    context.load_verify_locations(cafile=str(files.revocation_list))
    context.verify_flags |= ssl.VERIFY_CRL_CHECK_LEAF
    context.verify_mode = ssl.CERT_REQUIRED


def server_context(files: TLSFiles) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    _trust(context, files)
    return context


def client_context(files: TLSFiles) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    _trust(context, files)
    context.check_hostname = True
    return context
