# ServiceNow OAuth 2.0 Python Client

A lightweight Python client for integrating with ServiceNow REST APIs using **OAuth 2.0** (`refresh_token`, `client_credentials`, and `password` bootstrap fallback), designed around least-privilege access, in-memory token caching, and automatic `401` / transient-error retry handling.

---

## Architecture & OAuth Flow

```mermaid
sequenceDiagram
    participant App as Python Client (ServiceNowClient)
    participant Env as .env / Secrets Store
    participant SN as ServiceNow (/oauth_token.do)
    participant API as ServiceNow Table API

    App->>Env: Load CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN
    alt Cached access_token valid
        App->>API: GET /api/now/table/{table} (Bearer token)
    else Token missing or expired
        App->>SN: POST /oauth_token.do (grant_type=refresh_token | client_credentials)
        SN-->>App: access_token + expires_in
        App->>App: Cache token & expiry timestamp
        App->>API: GET /api/now/table/{table} (Bearer token)
    end
    API-->>App: JSON records or ServiceNowAPIError(status_code, body)
```

---

## Project Structure

```text
Servicenow_Oauth/
├── .github/workflows/ci.yml     # GitHub Actions pytest pipeline
├── tests/test_servicenow_client.py # Unit tests (token caching, 401 retry, error handling)
├── servicenow_client.py         # Core ServiceNowClient & ServiceNowAPIError
├── generate_tokens.py           # One-time CLI helper to exchange credentials for a refresh token
├── access_with_refresh_token.py # Minimal passwordless refresh-token usage example
├── demo_client.py               # End-to-end demo querying active incidents
├── requirements.txt             # Runtime dependencies
└── .env.example                 # Environment variable template
```

---

## Configuration

Copy `.env.example` to `.env` and configure your ServiceNow OAuth Application Registry credentials:

```env
SERVICENOW_INSTANCE=your_instance_name   # e.g., dev12345 (without https:// or .service-now.com)
CLIENT_ID=your_oauth_client_id
CLIENT_SECRET=your_oauth_client_secret

# Recommended (Passwordless):
REFRESH_TOKEN=your_long_lived_refresh_token

# Optional (Only for one-time token generation via generate_tokens.py):
# USERNAME=python_api_user
# PASSWORD=your_service_account_password
```

### ServiceNow Setup Summary
1. Create a dedicated **Web Service Access Only** integration user with least-privilege roles (e.g., `snc_platform_rest_api_access`, `itil`).
2. Create an OAuth Application Registry (**Create an OAuth API endpoint for external clients**), set scope to **Broadly Scoped** if querying global tables (e.g., `incident`), and map the integration user.
3. Run `python generate_tokens.py` once to obtain a `REFRESH_TOKEN`, save it to `.env`, and remove `USERNAME`/`PASSWORD`.

---

## Installation & Usage

```bash
git clone https://github.com/Gokul-Elangovan/Servicenow_Oauth.git
cd Servicenow_Oauth
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

```python
from servicenow_client import ServiceNowClient, ServiceNowAPIError

client = ServiceNowClient()
incidents = client.get_records(
    table_name="incident",
    query="active=true",
    fields=["sys_id", "number", "short_description", "priority", "state"],
    limit=5,
)
```

Run the interactive demo:
```bash
python demo_client.py
```

---

## Testing

```bash
pytest -v
```

---

## Engineering Decisions & Trade-offs

- **Refresh Token + Client Credentials over Basic Auth:** Eliminates storing/transmitting user passwords on every API call and scopes access to an OAuth Application Registry.
- **`requests.Session()` with Exponential Backoff:** Reuses TCP/TLS connections and retries idempotent methods (`GET`, `HEAD`, `OPTIONS`, `PUT`, `DELETE`) on `429`/`5xx`, while keeping `POST` excluded from automatic blind retries.
- **`load_dotenv(override=True)`:** Prevents OS-level environment variables (such as Windows `USERNAME`) from silently overriding `.env` service account credentials.
- **Dedicated `ServiceNowAPIError`:** Preserves HTTP `status_code` and `response_text` for deterministic upstream error handling.

## Known Limitations & Planned Improvements

- **Refresh Token Persistence:** Rotated refresh tokens returned during renewal are cached in memory for the current client instance; callers needing cross-process persistence should persist `client.refresh_token` to a secrets manager.
- **Async Support:** Currently synchronous (`requests`); an `httpx.AsyncClient` variant can be added for high-concurrency async services.
