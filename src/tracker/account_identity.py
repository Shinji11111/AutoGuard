"""Exact broker server/login identity, shared with the launcher contract."""
import hashlib
import re


def account_id(login, server):
    login = str(login)
    if not re.fullmatch(r'[0-9]{4,12}', login) or not isinstance(server, str) or not server.strip():
        raise ValueError('Complete broker server/login identity required')
    return hashlib.sha256((server+'\n'+login).encode('utf-8')).hexdigest()[:24]


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{24}', value) is not None
