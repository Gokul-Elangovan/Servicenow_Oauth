from __future__ import annotations

import logging
import os
import time
from typing import Any

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger("ServiceNowClient")
logger.addHandler(logging.NullHandler())


class ServiceNowAPIError(Exception):
    """Exception raised for errors in the ServiceNow API responses."""

    def __init__(self, status_code: int, response_text: str) -> None:
        super().__init__(f"ServiceNow API Error: Status {status_code}. Response: {response_text}")
        self.status_code = status_code
        self.response_text = response_text


def _build_retry_session(max_retries: int = 3, backoff_factor: float = 0.5) -> requests.Session:
    """Create a requests.Session configured with exponential backoff on transient errors."""
    session = requests.Session()
    retry = Retry(
        total=max_retries,
        connect=max_retries,
        read=max_retries,
        status=max_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class ServiceNowClient:
    """
    Python client for ServiceNow REST APIs supporting:
    1. OAuth 2.0 Refresh Token Flow (passwordless).
    2. OAuth 2.0 Client Credentials Flow (passwordless machine-to-machine).
    3. OAuth 2.0 Password Flow (fallback helper to generate a refresh token).
    """

    def __init__(
        self,
        instance: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        timeout: float = 30.0,
        session: requests.Session | None = None,
    ) -> None:
        # Load environment variables (override=True ensures system-defined vars like USERNAME do not conflict)
        load_dotenv(override=True)

        raw_instance = instance or os.getenv("SERVICENOW_INSTANCE")
        if not raw_instance:
            raise ValueError("ServiceNow instance must be provided or set in SERVICENOW_INSTANCE environment variable.")

        # Clean the instance name (e.g. https://dev12345.service-now.com -> dev12345)
        self.instance = (
            raw_instance.replace("https://", "")
            .replace("http://", "")
            .replace(".service-now.com", "")
            .rstrip("/")
            .strip()
        )

        self.client_id = (client_id or os.getenv("CLIENT_ID", "")).strip()
        self.client_secret = (client_secret or os.getenv("CLIENT_SECRET", "")).strip()
        self.refresh_token = (refresh_token or os.getenv("REFRESH_TOKEN", "")).strip()

        # Username and password used only as a fallback to generate a refresh token
        self.username = os.getenv("USERNAME", "").strip()
        self.password = os.getenv("PASSWORD", "").strip()

        if not self.client_id or not self.client_secret:
            raise ValueError("Both CLIENT_ID and CLIENT_SECRET must be provided or set in the environment.")

        self.base_url = f"https://{self.instance}.service-now.com"
        self.token_url = f"{self.base_url}/oauth_token.do"
        self.timeout = timeout
        self.session = session or _build_retry_session()

        # Token caching attributes
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    def _fetch_access_token(self) -> str:
        """Fetch a new access token using the highest-priority available OAuth grant."""
        if self.refresh_token:
            logger.info("Fetching new OAuth access token using Refresh Token grant...")
            payload = {
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
            }
        elif self.username and self.password:
            logger.info("Fetching new OAuth tokens using Password grant fallback...")
            payload = {
                "grant_type": "password",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "username": self.username,
                "password": self.password,
            }
        else:
            logger.info("Fetching new OAuth access token using Client Credentials grant...")
            payload = {
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            }

        try:
            response = self.session.post(self.token_url, data=payload, timeout=self.timeout)

            if response.status_code != 200:
                logger.error("Failed to fetch token: HTTP %s - %s", response.status_code, response.text)
                raise ServiceNowAPIError(response.status_code, response.text)

            token_data = response.json()
            if "access_token" not in token_data:
                raise ValueError(f"Invalid token response from ServiceNow: {token_data}")

            self._access_token = token_data["access_token"]

            if "refresh_token" in token_data:
                self.refresh_token = token_data["refresh_token"]
                logger.info("New refresh token received and cached.")

            # Cache the token expiration time with a 60-second buffer
            expires_in = float(token_data.get("expires_in", 1800))
            self._token_expires_at = time.time() + expires_in - 60.0

            logger.info("Successfully authenticated and received access token.")
            return self._access_token

        except Exception:
            logger.exception("Exception occurred during token fetch")
            raise

    def get_token(self) -> str:
        """Return a cached valid token, or fetch a new one if expired."""
        if not self._access_token or time.time() >= self._token_expires_at:
            return self._fetch_access_token()
        return self._access_token

    def _get_headers(self) -> dict[str, str]:
        """Generate standard headers including the Authorization bearer token."""
        return {
            "Authorization": f"Bearer {self.get_token()}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        retry_on_auth_fail: bool = True,
        **kwargs: Any,
    ) -> Any:
        """Send an HTTP request to ServiceNow API with token injection and auto-retry on 401."""
        if not endpoint.startswith("/"):
            endpoint = f"/{endpoint}"

        url = f"{self.base_url}{endpoint}"
        headers = self._get_headers()
        request_timeout = kwargs.pop("timeout", self.timeout)

        logger.debug("Sending %s request to %s", method, url)

        response = self.session.request(
            method=method,
            url=url,
            headers=headers,
            params=params,
            json=json,
            timeout=request_timeout,
            **kwargs,
        )

        # Auto-retry once on 401 Unauthorized (token might have expired early or been revoked)
        if response.status_code == 401 and retry_on_auth_fail:
            logger.warning("Received 401 Unauthorized. Clearing token cache and retrying...")
            self._access_token = None
            self._token_expires_at = 0.0
            headers = self._get_headers()
            response = self.session.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=json,
                timeout=request_timeout,
                **kwargs,
            )

        if not (200 <= response.status_code < 300):
            raise ServiceNowAPIError(response.status_code, response.text)

        if response.status_code == 204 or not response.text:
            return None

        return response.json().get("result")

    # -------------------------------------------------------------------------
    # Convenience Methods for Table API (CRUD)
    # -------------------------------------------------------------------------

    def get_records(
        self,
        table_name: str,
        query: str | None = None,
        fields: list[str] | tuple[str, ...] | str | None = None,
        limit: int | None = 10,
        offset: int | None = None,
    ) -> Any:
        """Fetch multiple records from a specified ServiceNow table."""
        endpoint = f"/api/now/table/{table_name}"
        params: dict[str, Any] = {}

        if limit is not None:
            params["sysparm_limit"] = limit
        if offset is not None:
            params["sysparm_offset"] = offset
        if query:
            params["sysparm_query"] = query
        if fields:
            params["sysparm_fields"] = ",".join(fields) if isinstance(fields, (list, tuple)) else fields

        return self.request("GET", endpoint, params=params)

    def get_record_by_id(
        self,
        table_name: str,
        sys_id: str,
        fields: list[str] | tuple[str, ...] | str | None = None,
    ) -> Any:
        """Fetch a single record by its sys_id."""
        endpoint = f"/api/now/table/{table_name}/{sys_id}"
        params: dict[str, Any] = {}
        if fields:
            params["sysparm_fields"] = ",".join(fields) if isinstance(fields, (list, tuple)) else fields

        return self.request("GET", endpoint, params=params)

    def create_record(self, table_name: str, data: dict[str, Any]) -> Any:
        """Create a new record in a specified table."""
        endpoint = f"/api/now/table/{table_name}"
        return self.request("POST", endpoint, json=data)

    def update_record(
        self,
        table_name: str,
        sys_id: str,
        data: dict[str, Any],
        partial: bool = True,
    ) -> Any:
        """Update an existing record (PATCH for partial, PUT for full replace)."""
        endpoint = f"/api/now/table/{table_name}/{sys_id}"
        method = "PATCH" if partial else "PUT"
        return self.request(method, endpoint, json=data)

    def delete_record(self, table_name: str, sys_id: str) -> bool:
        """Delete a record from a specified table."""
        endpoint = f"/api/now/table/{table_name}/{sys_id}"
        self.request("DELETE", endpoint)
        return True
