import hashlib
import secrets


def make_certificate_id(completion_reference):
    suffix = hashlib.sha256(completion_reference.encode()).hexdigest()[:12].upper()
    return f"A7-CERT-{suffix}"
