import os
import time
import logging
import requests
from dotenv import load_dotenv

# Set up basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("ServiceNowClient")

class ServiceNowAPIError(Exception):
    """Exception raised for errors in the ServiceNow API responses."""
    def __init__(self, status_code, response_text):
        super().__init__(f"ServiceNow API Error: Status {status_code}. Response: {response_text}")
        self.status_code = status_code
        self.response_text = response_text


class ServiceNowClient:
    """
    A robust Python client for ServiceNow supporting:
    1. OAuth 2.0 Refresh Token Flow (No username/password needed).
    2. OAuth 2.0 Client Credentials Flow (No username/password needed).
    3. OAuth 2.0 Password Flow (Fallback/Helper to generate a refresh token).
    """
    def __init__(self, instance=None, client_id=None, client_secret=None, refresh_token=None):
        # Load environment variables (override=True ensures system-defined vars like USERNAME do not conflict)
        load_dotenv(override=True)
        
        raw_instance = instance or os.getenv("SERVICENOW_INSTANCE")
        if not raw_instance:
            raise ValueError("ServiceNow instance must be provided or set in SERVICENOW_INSTANCE environment variable.")
        
        # Clean the instance name (e.g. dev406423.service-now.com -> dev406423)
        self.instance = (
            raw_instance.replace("https://", "")
            .replace(".service-now.com", "")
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
        
        # Token caching attributes
        self._access_token = None
        self._token_expires_at = 0.0

    def _fetch_access_token(self):
        """Fetches a new access token depending on available credentials."""
        # Scenario A: Refresh Token Flow (Passwordless)
        if self.refresh_token:
            logger.info("Fetching new OAuth access token using Refresh Token grant...")
            payload = {
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token
            }
        # Scenario B: Username/Password Flow (Convenience fallback to generate a new refresh token)
        elif self.username and self.password:
            logger.info("Fetching new OAuth tokens using Password grant fallback...")
            payload = {
                "grant_type": "password",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "username": self.username,
                "password": self.password
            }
        # Scenario C: Client Credentials Flow (Passwordless machine-to-machine)
        else:
            logger.info("Fetching new OAuth access token using Client Credentials grant...")
            payload = {
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret
            }
        
        try:
            response = requests.post(self.token_url, data=payload, timeout=30)
            
            if response.status_code != 200:
                logger.error(f"Failed to fetch token: HTTP {response.status_code} - {response.text}")
                raise ServiceNowAPIError(response.status_code, response.text)
                
            token_data = response.json()
            if "access_token" not in token_data:
                raise ValueError(f"Invalid token response from ServiceNow: {token_data}")
                
            self._access_token = token_data["access_token"]
            
            # If a new refresh token was returned (like in Password flow), cache it
            if "refresh_token" in token_data:
                self.refresh_token = token_data["refresh_token"]
                logger.info("New refresh token received and cached.")
                
            # Cache the token expiration time with a 60-second buffer
            expires_in = float(token_data.get("expires_in", 1800))
            self._token_expires_at = time.time() + expires_in - 60.0
            
            logger.info("Successfully authenticated and received access token.")
            return self._access_token
            
        except Exception as e:
            logger.exception("Exception occurred during token fetch")
            raise e

    def get_token(self):
        """Returns a cached valid token, or fetches a new one if expired."""
        if not self._access_token or time.time() >= self._token_expires_at:
            return self._fetch_access_token()
        return self._access_token

    def _get_headers(self):
        """Generates standard headers including the Authorization bearer token."""
        return {
            "Authorization": f"Bearer {self.get_token()}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

    def request(self, method, endpoint, params=None, json=None, retry_on_auth_fail=True, **kwargs):
        """
        Sends an HTTP request to ServiceNow API with token injection and auto-retry on 401.
        
        :param method: HTTP method (GET, POST, PUT, DELETE, PATCH)
        :param endpoint: API endpoint path (e.g. '/api/now/table/incident')
        :param params: URL query parameters
        :param json: JSON body payload
        :param retry_on_auth_fail: Retry the request once if 401 Unauthorized is returned (in case token expired)
        """
        # Ensure endpoint starts with '/'
        if not endpoint.startswith("/"):
            endpoint = f"/{endpoint}"
            
        url = f"{self.base_url}{endpoint}"
        headers = self._get_headers()
        
        logger.debug(f"Sending {method} request to {url}")
        
        response = requests.request(
            method=method,
            url=url,
            headers=headers,
            params=params,
            json=json,
            timeout=30,
            **kwargs
        )
        
        # Auto-retry once on 401 Unauthorized (token might have expired early or been revoked)
        if response.status_code == 401 and retry_on_auth_fail:
            logger.warning("Received 401 Unauthorized. Clearing token cache and retrying...")
            self._access_token = None
            self._token_expires_at = 0.0
            # Update headers with new token
            headers = self._get_headers()
            response = requests.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=json,
                timeout=30,
                **kwargs
            )
            
        if not (200 <= response.status_code < 300):
            raise ServiceNowAPIError(response.status_code, response.text)
            
        # Success, parse JSON if response contains content
        if response.status_code == 204 or not response.text:
            return None
            
        return response.json().get("result")

    # -------------------------------------------------------------------------
    # Convenience Methods for Table API (CRUD)
    # -------------------------------------------------------------------------
    
    def get_records(self, table_name, query=None, fields=None, limit=10, offset=None):
        """
        Fetches multiple records from a specified ServiceNow table.
        
        :param table_name: ServiceNow table name (e.g., 'incident')
        :param query: ServiceNow sysparm_query string (e.g., 'active=true^priority=1')
        :param fields: List or tuple of fields to return (e.g., ['number', 'short_description'])
        :param limit: Maximum number of records to return
        :param offset: Pagination offset (sysparm_offset)
        """
        endpoint = f"/api/now/table/{table_name}"
        params = {}
        
        if limit is not None:
            params["sysparm_limit"] = limit
        if offset is not None:
            params["sysparm_offset"] = offset
        if query:
            params["sysparm_query"] = query
        if fields:
            # Convert list of fields to a comma-separated string
            params["sysparm_fields"] = ",".join(fields) if isinstance(fields, (list, tuple)) else fields
            
        return self.request("GET", endpoint, params=params)

    def get_record_by_id(self, table_name, sys_id, fields=None):
        """
        Fetches a single record by its sys_id.
        
        :param table_name: ServiceNow table name (e.g., 'incident')
        :param sys_id: Unique sys_id of the record
        :param fields: List or tuple of fields to return
        """
        endpoint = f"/api/now/table/{table_name}/{sys_id}"
        params = {}
        if fields:
            params["sysparm_fields"] = ",".join(fields) if isinstance(fields, (list, tuple)) else fields
            
        return self.request("GET", endpoint, params=params)

    def create_record(self, table_name, data):
        """
        Creates a new record in a specified table.
        
        :param table_name: ServiceNow table name
        :param data: Dict containing field name-value pairs for the new record
        """
        endpoint = f"/api/now/table/{table_name}"
        return self.request("POST", endpoint, json=data)

    def update_record(self, table_name, sys_id, data, partial=True):
        """
        Updates an existing record.
        
        :param table_name: ServiceNow table name
        :param sys_id: Unique sys_id of the record
        :param data: Dict containing field name-value pairs to update
        :param partial: If True, uses PATCH (partial update). If False, uses PUT (full replace).
        """
        endpoint = f"/api/now/table/{table_name}/{sys_id}"
        method = "PATCH" if partial else "PUT"
        return self.request(method, endpoint, json=data)

    def delete_record(self, table_name, sys_id):
        """
        Deletes a record from a specified table.
        
        :param table_name: ServiceNow table name
        :param sys_id: Unique sys_id of the record to delete
        """
        endpoint = f"/api/now/table/{table_name}/{sys_id}"
        self.request("DELETE", endpoint)
        return True
