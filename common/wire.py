"""Authenticate command and reported-state envelopes on the local MQTT bus."""
import hashlib
import hmac
import json
import os
from pathlib import Path


def secret():
    path = Path(os.getenv('MQTT_SIGNING_KEY_FILE','/run/secrets/mqtt-signing.key'))
    value = path.read_bytes().strip()
    if len(value) < 32:
        raise RuntimeError('MQTT signing key must contain at least 32 bytes')
    return value


def canonical(payload):
    return json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def sign(payload, channel):
    body = {k:v for k,v in payload.items() if k != '_signature'}
    return {**body,'_signature':hmac.new(secret(),channel.encode()+b'\0'+canonical(body),hashlib.sha256).hexdigest()}


def verify(payload, channel):
    if not isinstance(payload,dict) or not isinstance(payload.get('_signature'),str):
        return False
    return hmac.compare_digest(sign(payload,channel)['_signature'],payload['_signature'])
