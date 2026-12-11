import secrets


def completion_reference():
    return "A7-" + secrets.token_hex(8).upper()
