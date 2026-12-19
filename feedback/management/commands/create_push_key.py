import base64
from pathlib import Path
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.core.management.base import BaseCommand
from py_vapid import Vapid


class Command(BaseCommand):
    help = "Write a new private VAPID key outside the project and print the public setting."

    def add_arguments(self, parser):
        parser.add_argument("destination")

    def handle(self, destination, **options):
        key = Vapid()
        key.generate_keys()
        path = Path(destination).resolve()
        with path.open("xb") as output:
            path.chmod(0o600)
            output.write(key.private_pem())
        raw = key.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        self.stdout.write("PUSH_PUBLIC=" + base64.urlsafe_b64encode(raw).decode().rstrip("="))
        self.stdout.write(f"PUSH_PRIVATE={path}")
