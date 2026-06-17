import os
import sys
from servicenow_client import ServiceNowClient, ServiceNowAPIError

def main():
    print("==========================================================")
    print("ServiceNow Passwordless Integration Demo")
    print("==========================================================\n")
    
    # 1. Instantiate the ServiceNowClient
    try:
        client = ServiceNowClient()
        print(f"[+] Client initialized for instance: {client.instance}")
        print(f"[+] Client ID: {client.client_id[:8]}...[hidden]")
        
        # Trigger authentication early to fetch token and cache refresh token
        print("[*] Performing OAuth authentication...")
        token = client.get_token()
        
        if os.getenv("REFRESH_TOKEN"):
            print("[+] Authentication Mode: OAuth Refresh Token Flow (Passwordless) - SUCCESS")
        elif client.username and client.password:
            print("[+] Authentication Mode: OAuth Password Flow (Fallback / Token Generator) - SUCCESS")
            if client.refresh_token:
                print("\n==========================================================")
                print("PASSWORDLESS SETUP SUGGESTION:")
                print("You authenticated using Username/Password, and a Refresh Token was generated:")
                print(f"REFRESH_TOKEN={client.refresh_token}")
                print("\nTo go fully passwordless in your code:")
                print("1. Add the REFRESH_TOKEN line above to your .env file.")
                print("2. Remove or comment out USERNAME and PASSWORD from your .env file.")
                print("==========================================================\n")
        else:
            print("[+] Authentication Mode: OAuth Client Credentials Flow (Passwordless) - SUCCESS")
            
    except ServiceNowAPIError as e:
        print(f"[!] Authentication Error ({e.status_code}): {e.response_text}")
        print("\n[!] Troubleshooting Authentication Failure:")
        if not os.getenv("USERNAME"):
            print("    1. Verify that 'glide.oauth.inbound.client.credential.grant_type.enabled' is 'true' in ServiceNow System Properties.")
            print("    2. Verify that you have mapped a user under 'OAuth Application User' in your ServiceNow Application Registry record.")
        else:
            print("    1. Check if USERNAME and PASSWORD are correct in your .env.")
            print("    2. Verify the Client ID and Client Secret in your .env.")
        sys.exit(1)
    except ValueError as e:
        print(f"[!] Initialization Error: {e}")
        print("\nMake sure you have a .env file with the following variables defined:")
        print("  SERVICENOW_INSTANCE=your_instance_name")
        print("  CLIENT_ID=your_oauth_client_id")
        print("  CLIENT_SECRET=your_oauth_client_secret\n")
        sys.exit(1)
    except Exception as e:
        print(f"[!] Unexpected authentication error: {e}")
        sys.exit(1)

    # 2. Fetch Incidents
    print("\n--- Endpoint 1: Fetching Active Incidents (Table API) ---")
    try:
        incidents = client.get_records(
            table_name="incident",
            query="active=true",
            fields=["sys_id", "number", "short_description", "priority", "state"],
            limit=3
        )
        print(f"[+] Successfully fetched {len(incidents)} active incident(s):")
        for inc in incidents:
            print(f"    - {inc.get('number')}: {inc.get('short_description')} (Priority: {inc.get('priority')})")
    except ServiceNowAPIError as e:
        print(f"[!] API Error ({e.status_code}): {e.response_text}")
        if "Access to unscoped api is not allowed" in e.response_text or e.status_code == 403:
            print("\n[!] Troubleshooting Scope Restrictions (HTTP 403 Forbidden):")
            print("    1. Go to your ServiceNow instance's Application Registry.")
            print("    2. Open the record for this client ID.")
            print("    3. Change 'Scope Restriction' from 'Securely Scoped' to 'Broadly Scoped'.")
            print("    4. Save the record and retry.")
    except Exception as e:
        print(f"[!] Unexpected error: {e}")

    # 3. Access another endpoint (e.g. Users Table)
    print("\n--- Endpoint 2: Fetching Active Users (Table API) ---")
    try:
        users = client.get_records(
            table_name="sys_user",
            query="active=true",
            fields=["user_name", "first_name", "last_name", "email"],
            limit=3
        )
        print(f"[+] Successfully fetched {len(users)} active user(s):")
        for user in users:
            name = f"{user.get('first_name', '')} {user.get('last_name', '')}".strip()
            print(f"    - Username: {user.get('user_name')} | Name: {name or 'N/A'} | Email: {user.get('email', 'N/A')}")
    except ServiceNowAPIError as e:
        print(f"[!] API Error while fetching users ({e.status_code}): {e.response_text}")

    # 4. Access another endpoint (e.g. Change Requests)
    print("\n--- Endpoint 3: Fetching Change Requests (Table API) ---")
    try:
        changes = client.get_records(
            table_name="change_request",
            fields=["number", "type", "short_description", "state"],
            limit=3
        )
        print(f"[+] Successfully fetched {len(changes)} change request(s):")
        for change in changes:
            print(f"    - {change.get('number')}: {change.get('short_description')} (Type: {change.get('type')})")
    except ServiceNowAPIError as e:
        print(f"[!] API Error while fetching change requests ({e.status_code}): {e.response_text}")

    # 5. Perform CRUD demonstration: Create, Read, Update, Delete
    print("\n--- Endpoint 4: CRUD Operations on 'incident' ---")
    try:
        # Create
        new_incident_data = {
            "short_description": "Passwordless API Integration Test Incident",
            "comments": "This incident was created via Python using OAuth without username/password in requests."
        }
        print("[*] Creating a new incident...")
        created_record = client.create_record("incident", new_incident_data)
        sys_id = created_record.get("sys_id")
        number = created_record.get("number")
        print(f"[+] Created incident {number} with sys_id: {sys_id}")

        # Read specific record
        print(f"[*] Reading the created record ({number})...")
        fetched_record = client.get_record_by_id("incident", sys_id, fields=["number", "short_description", "comments"])
        print(f"[+] Read result: {fetched_record.get('number')} - {fetched_record.get('short_description')}")

        # Update
        update_data = {
            "short_description": "UPDATED: Passwordless API Integration Test Incident",
            "work_notes": "Updating the short description to test PATCH functionality."
        }
        print(f"[*] Updating incident {number}...")
        updated_record = client.update_record("incident", sys_id, update_data)
        print(f"[+] Updated incident short description: {updated_record.get('short_description')}")

        # Delete
        print(f"[*] Deleting incident {number} (sys_id: {sys_id})...")
        client.delete_record("incident", sys_id)
        print(f"[+] Deleted incident successfully.")

    except ServiceNowAPIError as e:
        print(f"[!] API CRUD Error ({e.status_code}): {e.response_text}")
    except Exception as e:
        print(f"[!] Unexpected error during CRUD: {e}")

if __name__ == "__main__":
    main()
