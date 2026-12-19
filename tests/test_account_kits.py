import tempfile
import unittest
import zipfile
from pathlib import Path


def _write_zip(path: Path, entries: dict) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in entries.items():
            if isinstance(data, str):
                data = data.encode("utf-8")
            zf.writestr(name, data)
    return path


def _ciso_entries() -> dict:
    return {
        "rcapi.properties": (
            "rcapi-base-url=https://rcapi.example:8443\n"
            "rcapi-username=alice\n"
            "rcapi-key-uuid=00000000-0000-0000-0000-000000000000\n"
        ),
        "rcapi-user.key": "login-key",
        "rcapi-ca.crt": "ca",
        "rcapi-client.crt": "cert",
        "rcapi-client.key": "client-key",
    }


class AdminKitTests(unittest.TestCase):
    def test_enterprise_zip_installs_properties_license_and_org_ca(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "altastata-myorg-alice.admin.zip",
                {
                    "altastata-myorg-alice.user.properties": "myuser=alice\naccounttype=google-secure\n",
                    "license.jwt": "aaa.bbb.ccc",
                    "org-ca.pem": "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n",
                },
            )
            account = root / "google.rsa.alice"
            account.mkdir()
            (account / "private.key").write_text("local-key", encoding="utf-8")

            installed = install_admin_kit(zip_path, account)

            self.assertEqual("altastata-myorg-alice.user.properties", installed.name)
            self.assertEqual(
                "myuser=alice\naccounttype=google-secure\n",
                installed.read_text(encoding="utf-8"),
            )
            self.assertTrue((account / "license.jwt").is_file())
            self.assertTrue((account / "org-ca.pem").is_file())
            self.assertEqual("local-key", (account / "private.key").read_text(encoding="utf-8"))

    def test_community_zip_installs_only_properties(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "altastata-myorg-bob.admin.zip",
                {"altastata-myorg-bob.user.properties": "myuser=bob\n"},
            )
            account = root / "amazon.rsa.bob"
            install_admin_kit(zip_path, account)

            self.assertTrue((account / "altastata-myorg-bob.user.properties").is_file())
            self.assertFalse((account / "license.jwt").exists())
            self.assertFalse((account / "org-ca.pem").exists())

    def test_install_replaces_existing_user_properties_and_keeps_keys(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "kit.admin.zip",
                {"altastata-myorg-carol.user.properties": "myuser=carol\n"},
            )
            account = root / "localfs.rsa.carol"
            account.mkdir()
            (account / "my.user.properties").write_text("old=true\n", encoding="utf-8")
            (account / "private.key").write_text("keep-me", encoding="utf-8")

            install_admin_kit(zip_path, account)

            self.assertFalse((account / "my.user.properties").exists())
            self.assertEqual("keep-me", (account / "private.key").read_text(encoding="utf-8"))
            self.assertEqual(
                "myuser=carol\n",
                (account / "altastata-myorg-carol.user.properties").read_text(encoding="utf-8"),
            )

    def test_ignores_foreign_secrets_in_zip(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "mixed.admin.zip",
                {
                    "private.key": "nope",
                    "altastata-myorg-alice.user.properties": "myuser=alice\n",
                },
            )
            account = root / "safe.rsa.alice"
            install_admin_kit(zip_path, account)
            self.assertTrue((account / "altastata-myorg-alice.user.properties").is_file())
            self.assertFalse((account / "private.key").exists())

    def test_rejects_zip_slip(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "slip.admin.zip",
                {"../escape.user.properties": "myuser=evil\n"},
            )
            account = root / "safe.rsa.alice2"
            with self.assertRaises(ValueError) as cm:
                install_admin_kit(zip_path, account)
            self.assertIn("outside", str(cm.exception))
            self.assertFalse((root / "escape.user.properties").exists())

    def test_rejects_kit_without_properties(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(root / "emptyish.admin.zip", {"license.jwt": "aaa.bbb.ccc"})
            account = root / "acct"
            with self.assertRaises(ValueError) as cm:
                install_admin_kit(zip_path, account)
            self.assertIn("user.properties", str(cm.exception))

    def test_flattens_nested_zip_entry(self):
        from altastata.account_kits import install_admin_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "nested.admin.zip",
                {"kit/altastata-myorg-alice.user.properties": "myuser=alice\n"},
            )
            account = root / "nested.rsa.alice"
            installed = install_admin_kit(zip_path, account)
            self.assertEqual("altastata-myorg-alice.user.properties", installed.name)


class CisoKitTests(unittest.TestCase):
    def test_admin_kit_then_ciso_zip_keeps_both(self):
        from altastata.account_kits import install_admin_kit, install_ciso_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            admin_zip = _write_zip(
                root / "alice.admin.zip",
                {
                    "altastata-myorg-alice.user.properties": (
                        "myuser=alice\nkey-protection=RCAPI\nmetadata-encryption=RSA\n"
                    ),
                    "license.jwt": "aaa.bbb.ccc",
                    "org-ca.pem": "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n",
                },
            )
            ciso_zip = _write_zip(root / "alice.rcapi.zip", _ciso_entries())
            account = root / "google.rsa.rcapi.alice"
            install_admin_kit(admin_zip, account)
            install_ciso_kit(ciso_zip, account)

            self.assertTrue((account / "altastata-myorg-alice.user.properties").is_file())
            self.assertTrue((account / "license.jwt").is_file())
            self.assertTrue((account / "rcapi.properties").is_file())
            self.assertTrue((account / "rcapi-user.key").is_file())
            self.assertTrue((account / "rcapi-client.key").is_file())

    def test_ciso_zip_then_admin_kit_keeps_both(self):
        from altastata.account_kits import install_admin_kit, install_ciso_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ciso_zip = _write_zip(root / "first.rcapi.zip", _ciso_entries())
            admin_zip = _write_zip(
                root / "alice.admin.zip",
                {"altastata-myorg-alice.user.properties": "myuser=alice\nkey-protection=RCAPI\n"},
            )
            account = root / "google.rsa.rcapi.alice3"
            install_ciso_kit(ciso_zip, account)
            install_admin_kit(admin_zip, account)

            self.assertTrue((account / "rcapi-client.key").is_file())
            self.assertTrue((account / "altastata-myorg-alice.user.properties").is_file())
            self.assertIn(
                "rcapi-username=alice",
                (account / "rcapi.properties").read_text(encoding="utf-8"),
            )

    def test_ignores_admin_properties_inside_ciso_zip(self):
        from altastata.account_kits import install_ciso_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = _ciso_entries()
            entries["altastata-myorg-alice.user.properties"] = "myuser=alice\n"
            zip_path = _write_zip(root / "mixed.rcapi.zip", entries)
            account = root / "safe.rsa.rcapi"
            install_ciso_kit(zip_path, account)
            self.assertFalse((account / "altastata-myorg-alice.user.properties").exists())
            self.assertTrue((account / "rcapi.properties").is_file())

    def test_rejects_incomplete_ciso_zip(self):
        from altastata.account_kits import install_ciso_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(
                root / "partial.rcapi.zip",
                {"rcapi.properties": "rcapi-username=alice\n"},
            )
            account = root / "safe.rsa.rcapi3"
            with self.assertRaises(ValueError) as cm:
                install_ciso_kit(zip_path, account)
            self.assertIn("missing", str(cm.exception))

    def test_rejects_zip_slip(self):
        from altastata.account_kits import install_ciso_kit

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = _write_zip(root / "slip.rcapi.zip", {"../escape.key": "nope"})
            account = root / "safe.rsa.rcapi2"
            with self.assertRaises(ValueError) as cm:
                install_ciso_kit(zip_path, account)
            self.assertIn("outside", str(cm.exception))
            self.assertFalse((root / "escape.key").exists())


class KitCliTests(unittest.TestCase):
    def test_cli_import_admin_kit_and_ciso(self):
        from altastata.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            account = root / "google.rsa.rcapi.alice"
            account.mkdir()
            (account / "private.key").write_text("keep-me", encoding="utf-8")
            admin_zip = _write_zip(
                root / "alice.admin.zip",
                {"altastata-myorg-alice.user.properties": "myuser=alice\nkey-protection=RCAPI\n"},
            )
            ciso_zip = _write_zip(root / "alice.rcapi.zip", _ciso_entries())

            self.assertEqual(
                0,
                main(
                    [
                        "account",
                        "import-admin-kit",
                        "--account-dir",
                        str(account),
                        "--zip",
                        str(admin_zip),
                    ]
                ),
            )
            self.assertEqual(
                0,
                main(
                    [
                        "account",
                        "import-ciso",
                        "--account-dir",
                        str(account),
                        "--zip",
                        str(ciso_zip),
                    ]
                ),
            )
            self.assertTrue((account / "altastata-myorg-alice.user.properties").is_file())
            self.assertTrue((account / "rcapi.properties").is_file())
            self.assertEqual("keep-me", (account / "private.key").read_text(encoding="utf-8"))

    def test_cli_import_admin_kit_help(self):
        from altastata.cli import main

        with self.assertRaises(SystemExit) as cm:
            main(["account", "import-admin-kit", "--help"])
        self.assertEqual(0, cm.exception.code)


class FromUploadCisoFilesTests(unittest.TestCase):
    def test_from_upload_passes_ciso_files(self):
        from unittest.mock import patch

        from altastata.grpc_client import AltaStataGrpcClient, GrpcEndpoint

        files = {
            "license.jwt": "jwt.payload.sig",
            "org-ca.pem": "pem",
            **_ciso_entries(),
        }
        with patch("altastata.grpc_client._is_port_open", return_value=True), patch(
            "altastata.grpc_client._login_v2", return_value="sess-rcapi"
        ) as mock_login:
            client = AltaStataGrpcClient.from_upload(
                "myuser=catrina777\nkey-protection=RCAPI\nacccontainer-prefix=altastata-test-\naccounttype=google-secure\n",
                files,
                password="",
                endpoint=GrpcEndpoint(host="127.0.0.1", port=9877, secure=False),
                auto_start_server=False,
            )
            try:
                uploaded = mock_login.call_args.kwargs["account_files"]
                self.assertEqual(uploaded["rcapi.properties"], files["rcapi.properties"].encode("utf-8"))
                self.assertEqual(uploaded["rcapi-user.key"], b"login-key")
                self.assertEqual(uploaded["rcapi-client.key"], b"client-key")
                self.assertIn("license.jwt", uploaded)
            finally:
                try:
                    client.close()
                except Exception:
                    pass


if __name__ == "__main__":
    unittest.main()
