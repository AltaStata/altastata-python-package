# AltaStata Python — User Account Setup

Create keys (RCAPI: skip local key creation), send the **public key** to
your org admin, then install the Admin files next to your keys.
Admin sends `*user.properties` (Enterprise also `license.jwt` /
`org-ca.pem`) or an Admin kit zip. RCAPI users also install a CISO zip.
The same account folder works for Python, Java, Scala, S3, and gRPC.

Desktop UI and Admin Tool:
[USER_SETUP_GUIDE](https://github.com/AltaStata/sovereign-data-fabric/blob/main/docs/guides/USER_SETUP_GUIDE.md)
·
[ADMIN_TOOL_GUIDE](https://github.com/AltaStata/sovereign-data-fabric/blob/main/docs/guides/ADMIN_TOOL_GUIDE.md).
RCAPI on the HSM host:
[RCAPI_SETUP.md](https://github.com/AltaStata/sovereign-data-fabric/blob/main/altastata-admin/scripts/RCAPI_SETUP.md).

Put the files in `~/.altastata/accounts/<name>/`. The folder name is yours
to choose. The zip file name is only a delivery label.

## Create keys (CLI / SDK)

Same gRPC `AccountSetupService` as Desktop / Console. Gateway on **9877**
(auto-starts by default); Docker / remote bind:
`ALTASTATA_LOCAL_MODE_ALLOW_ACCOUNT_SETUP=true`.

### CLI

```bash
altastata help

altastata account create --type rsa --password 'secret' \
  --out ~/.altastata/accounts/amazon.rsa.alice --name amazon.rsa.alice

altastata account create --type pqc --password 'secret' \
  --out ~/.altastata/accounts/amazon.pqc.bob --name amazon.pqc.bob

altastata account change-password --account-dir ~/.altastata/accounts/amazon.rsa.alice
```

Use a **new** `--out` directory; send only the **public** key to the admin.
In scripts, prefer `--password-env` variants. `change-password` re-encrypts
keys on disk only. RCAPI keys stay on the HSM host; create the empty account
folder, then install the Admin files and the CISO zip.

### Python SDK

```python
from altastata import change_account_password, create_account

result = create_account(
    "rsa", "~/.altastata/accounts/amazon.rsa.alice",
    password="secret", name="amazon.rsa.alice",
)
print(result.suggested_display_name, sorted(result.account_files))

change_account_password(
    "~/.altastata/accounts/amazon.rsa.alice",
    current_password="secret", new_password="new-secret",
)
```

```python
from altastata import AccountSetupClient

with AccountSetupClient.connect() as client:
    result = client.generate_keys("pqc", password="secret", suggested_display_name="amazon.pqc.bob")
    result.write_to("~/.altastata/accounts/amazon.pqc.bob")
```

## Install the Admin files

Copy the files Admin sent, or import the Admin kit zip. Both put the same
files in the account folder.

- Community: copy `*user.properties` next to your keys.
- Enterprise / eval: also copy `license.jwt` and `org-ca.pem`.

```bash
altastata account import-admin-kit \
  --account-dir ~/.altastata/accounts/amazon.rsa.alice \
  --zip ~/Downloads/altastata-myorg-alice.admin.zip
```

```python
from altastata import install_admin_kit

install_admin_kit(
    "~/Downloads/altastata-myorg-alice.admin.zip",
    "~/.altastata/accounts/amazon.rsa.alice",
)
```

Import writes `*.user.properties` and, when the zip has them,
`license.jwt` and `org-ca.pem`. Existing local keys stay in place.
A previous `*.user.properties` in that folder is replaced.

## Install the CISO zip (RCAPI)

CISO sends `altastata-{org}-{user}.rcapi.zip` with `rcapi.properties`,
`rcapi-user.key`, `rcapi-ca.crt`, `rcapi-client.crt`, and `rcapi-client.key`.
Import the zip, or copy those five files into the account folder.
Import order relative to the Admin files does not matter.

```bash
altastata account import-ciso \
  --account-dir ~/.altastata/accounts/google.rsa.rcapi.alice \
  --zip ~/Downloads/altastata-myorg-alice.rcapi.zip
```

```python
from altastata import install_ciso_kit

install_ciso_kit(
    "~/Downloads/altastata-myorg-alice.rcapi.zip",
    "~/.altastata/accounts/google.rsa.rcapi.alice",
)
```

## Connect from Python

```python
from altastata import AltaStataFunctions

f = AltaStataFunctions.from_account_dir(
    "~/.altastata/accounts/amazon.rsa.alice",
    password="your-password",  # "" for HPCS / HSM / RCAPI
)
```

**Key types:** RSA — `private.key` + `public.key` + password. PQC — Kyber/Dilithium
files + password. HPCS — `hpcs-privkey.blob`, `hpcs.marker`, empty password.
HSM — Admin files only, empty password. RCAPI — Admin files plus CISO files,
empty password.

### Inline credentials

Notebooks / CI — same file contents as text:

```python
from altastata import AltaStataFunctions

altastata_functions = AltaStataFunctions.from_credentials(
    user_properties, private_key, password="my_password",
)
```

Enterprise and RCAPI uploads use `from_upload` with the file map
(`license.jwt`, `org-ca.pem`, and for RCAPI the CISO files). See
[PYTHON_API.md](PYTHON_API.md) and [ENTERPRISE.md](ENTERPRISE.md).

## Security notes

- Never share private keys or commit account folders / passwords to git.
- Passphrase at every login (RSA/PQC); empty for HPCS / HSM / RCAPI.
- CISO login keys stay with the user; Admin never needs those files.

## What to read next

| If you want… | Go to |
|--------------|--------|
| File ops | [HOWTO.md](HOWTO.md) |
| fsspec, PyTorch, LangChain, S3 | [INTEGRATIONS.md](INTEGRATIONS.md) |
| API reference | [PYTHON_API.md](PYTHON_API.md) |
| Enterprise files in Python | [ENTERPRISE.md](ENTERPRISE.md) |
