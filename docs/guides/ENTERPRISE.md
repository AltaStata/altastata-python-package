# Enterprise mode (Python)

Access models, Custodian, PQC, HSM/HPCS/RCAPI:
[ENTERPRISE.md](https://github.com/AltaStata/sovereign-data-fabric/blob/main/docs/guides/ENTERPRISE.md).
Account setup: [USER_SETUP_GUIDE.md](USER_SETUP_GUIDE.md).

## Account files

Community: keys + `*user.properties` → `from_account_dir` / `from_credentials`.
Admin sends those properties as a file or inside an Admin kit zip.

Enterprise / eval: also **`license.jwt`** and **`org-ca.pem`**. Copy the three
files into the account folder, or import the Admin kit zip
(`install_admin_kit` / `altastata account import-admin-kit`).
RCAPI also needs the CISO files (`install_ciso_kit` / `altastata account import-ciso`).

```python
from altastata import AltaStataFunctions

# Enterprise RSA / PQC: local private key plus the two Enterprise files
f = AltaStataFunctions.from_upload(
    user_properties,
    {
        "private.key": private_key_bytes,
        "license.jwt": license_jwt_bytes,
        "org-ca.pem": org_ca_pem_bytes,
    },
    password="your-password",
)

# RCAPI: Admin files plus CISO files, empty password
f = AltaStataFunctions.from_upload(
    user_properties,
    {
        "license.jwt": license_jwt_bytes,
        "org-ca.pem": org_ca_pem_bytes,
        "rcapi.properties": rcapi_properties_bytes,
        "rcapi-user.key": rcapi_user_key_bytes,
        "rcapi-ca.crt": rcapi_ca_crt_bytes,
        "rcapi-client.crt": rcapi_client_crt_bytes,
        "rcapi-client.key": rcapi_client_key_bytes,
    },
    password="",
)
```

Do not put the org CA **private** key on ordinary user accounts.
