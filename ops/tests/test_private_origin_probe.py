"""Exercise the private probe's loopback TLS and readiness contract."""

from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from ops.external_probe import probe_private


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        healthy = self.server.healthy
        body = b'{"status":"ok"}' if healthy else b'{"status":"degraded"}'
        self.send_response(200 if healthy else 503)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class PrivateOriginProbeTest(unittest.TestCase):
    def test_tls_and_readiness_transitions(self):
        name = "recaps-qa.test"
        with TemporaryDirectory() as folder:
            root = Path(folder)
            key = ec.generate_private_key(ec.SECP256R1())
            subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
            now = datetime.now(UTC)
            cert = (
                x509.CertificateBuilder()
                .subject_name(subject)
                .issuer_name(subject)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=1))
                .not_valid_after(now + timedelta(days=30))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
                .sign(key, hashes.SHA256())
            )
            ca, private_key = root / "cert.pem", root / "key.pem"
            ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            private_key.write_bytes(key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            with HTTPServer(("127.0.0.1", 0), Handler) as server:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.minimum_version = ssl.TLSVersion.TLSv1_2
                context.load_cert_chain(ca, private_key)
                server.socket = context.wrap_socket(server.socket, server_side=True)
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    server.healthy = True
                    self.assertEqual(probe_private(server.server_port, name, ca), set())
                    server.healthy = False
                    self.assertEqual(probe_private(server.server_port, name, ca), {"origin"})
                    server.healthy = True
                    self.assertEqual(probe_private(server.server_port, name, ca), set())
                    self.assertEqual(probe_private(server.server_port, "wrong.test", ca), {"tls"})
                    with self.assertRaises(ValueError):
                        probe_private(443, name, ca)
                    with self.assertRaises(ValueError):
                        probe_private(server.server_port, "staging.recaps.id", ca)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
