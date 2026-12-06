"""Envelope de backup autenticado: scrypt e AES-256-GCM, sem armazenar senhas."""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b'SMARTFILE-BACKUP\x01'
SALT_SIZE = 16
NONCE_SIZE = 12
TAG_SIZE = 16
CHUNK_SIZE = 1024 * 1024


def _key(password: str, salt: bytes) -> bytes:
    if not password or len(password) < 12:
        raise ValueError('A senha de backup deve conter pelo menos 12 caracteres.')
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode('utf-8'))


def encrypt_backup(source: Path, target: Path, password: str) -> None:
    salt, nonce = os.urandom(SALT_SIZE), os.urandom(NONCE_SIZE)
    header = MAGIC + salt + nonce
    encryptor = Cipher(algorithms.AES(_key(password, salt)), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    with source.open('rb') as src, target.open('xb') as dst:
        dst.write(header)
        for chunk in iter(lambda: src.read(CHUNK_SIZE), b''):
            dst.write(encryptor.update(chunk))
        dst.write(encryptor.finalize())
        dst.write(encryptor.tag)
        dst.flush()
        os.fsync(dst.fileno())


def decrypt_backup(source: Path, target: Path, password: str) -> None:
    """Descriptografa em staging privado; remove todo conteúdo se a autenticação falhar."""
    header_size = len(MAGIC) + SALT_SIZE + NONCE_SIZE
    created = False
    try:
        with source.open('rb') as src:
            header = src.read(header_size)
            if len(header) != header_size or not header.startswith(MAGIC):
                raise ValueError('Formato de backup criptografado inválido.')
            size = source.stat().st_size - header_size - TAG_SIZE
            if size < 0:
                raise ValueError('Backup criptografado incompleto.')
            src.seek(-TAG_SIZE, os.SEEK_END)
            tag = src.read(TAG_SIZE)
            src.seek(header_size)
            salt = header[len(MAGIC):len(MAGIC) + SALT_SIZE]
            nonce = header[-NONCE_SIZE:]
            decryptor = Cipher(algorithms.AES(_key(password, salt)), modes.GCM(nonce, tag)).decryptor()
            decryptor.authenticate_additional_data(header)
            with target.open('xb') as dst:
                created = True
                while size:
                    chunk = src.read(min(CHUNK_SIZE, size))
                    if not chunk:
                        raise ValueError('Backup criptografado incompleto.')
                    dst.write(decryptor.update(chunk))
                    size -= len(chunk)
                dst.write(decryptor.finalize())
                dst.flush()
                os.fsync(dst.fileno())
    except Exception:
        if created:
            target.unlink(missing_ok=True)
        raise
