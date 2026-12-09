from datetime import datetime, timedelta, timezone

import ssl
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from app.delivery.tls_context import TLSFiles, client_context, server_context


def test_contexts_require_verified_peers_and_hostname(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")])
    now = datetime.now(timezone.utc)
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                   .public_key(key.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
                   .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                   .sign(key, hashes.SHA256()))
    crl = (x509.CertificateRevocationListBuilder().issuer_name(name)
           .last_update(now - timedelta(minutes=1)).next_update(now + timedelta(days=1))
           .sign(key, hashes.SHA256()))
    cert_path, key_path, crl_path = (tmp_path / name for name in ("cert.pem", "key.pem", "crl.pem"))
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    crl_path.write_bytes(crl.public_bytes(serialization.Encoding.PEM))
    files = TLSFiles(cert_path, key_path, cert_path, crl_path)
    client, server = client_context(files), server_context(files)
    assert client.verify_mode == server.verify_mode == ssl.CERT_REQUIRED
    assert client.check_hostname
    assert client.minimum_version == server.minimum_version == ssl.TLSVersion.TLSv1_2
    assert client.verify_flags & ssl.VERIFY_CRL_CHECK_LEAF
    assert server.verify_flags & ssl.VERIFY_CRL_CHECK_LEAF
