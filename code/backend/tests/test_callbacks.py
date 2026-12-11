import base64
import json
import unittest
from hashlib import sha1

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.access import BusinessError
from app.callbacks import check_signature, decrypt_message
from app.config import Settings


class CallbackTest(unittest.TestCase):
    def test_signed_encrypted_payload_and_app_scope(self):
        key = bytes(range(32))
        token, timestamp, nonce = "test-token", "123456", "nonce"
        settings = Settings(
            app_env="trial", database_url="mysql+pymysql://localhost/unused",
            wechat_app_id="test-app", wechat_app_secret="local-placeholder",
            wechat_callback_token=token,
            wechat_callback_aes_key=base64.b64encode(key).decode().rstrip("="),
        )
        payload = {"Event": "wxa_media_check", "trace_id": "test-trace", "result": {"suggest": "pass"}}
        body = json.dumps(payload).encode()
        plain = b"0" * 16 + len(body).to_bytes(4, "big") + body + settings.wechat_app_id.encode()
        padding = 32 - len(plain) % 32
        encryptor = Cipher(algorithms.AES(key), modes.CBC(key[:16])).encryptor()
        encrypted = base64.b64encode(encryptor.update(plain + bytes([padding]) * padding)
                                     + encryptor.finalize()).decode()
        signature = sha1("".join(sorted([token, timestamp, nonce, encrypted])).encode()).hexdigest()
        check_signature(settings, signature, timestamp, nonce, encrypted)
        self.assertEqual(json.loads(decrypt_message(settings, encrypted)), payload)
        with self.assertRaises(BusinessError):
            check_signature(settings, signature, timestamp, nonce, encrypted + "x")
        with self.assertRaises(BusinessError):
            decrypt_message(settings.model_copy(update={"wechat_app_id": "other-app"}), encrypted)
