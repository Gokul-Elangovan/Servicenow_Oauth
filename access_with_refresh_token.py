import os
import requests
from dotenv import load_dotenv

def main():
    # Load env vars
    load_dotenv(override=True)
    
    instance = os.getenv("SERVICENOW_INSTANCE")
    client_id = os.getenv("CLIENT_ID")
    client_secret = os.getenv("CLIENT_SECRET")
    refresh_token = os.getenv("REFRESH_TOKEN")
    
    # We do NOT read or use USERNAME or PASSWORD here!
    
    if not all([instance, client_id, client_secret, refresh_token]):
        print("[!] Error: Missing required environment variables in .env.")
        print("Please ensure SERVICENOW_INSTANCE, CLIENT_ID, CLIENT_SECRET, and REFRESH_TOKEN are set.")
        return

    token_url = f"https://{instance}.service-now.com/oauth_token.do"
    
    print("[*] Retrieving a fresh access token using the REFRESH_TOKEN...")
    
    payload = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token
    }
    
    # Exchanging refresh token for access token
    token_response = requests.post(token_url, data=payload, timeout=30)
    
    if token_response.status_code != 200:
        print(f"[!] Token exchange failed: {token_response.status_code} - {token_response.text}")
        return
        
    token_data = token_response.json()
    access_token = token_data.get("access_token")
    print("[+] Successfully received fresh access token.")
    
    # Use the access token to fetch data (Table API)
    api_url = f"https://{instance}.service-now.com/api/now/table/incident"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json"
    }
    params = {
        "sysparm_limit": 3,
        "sysparm_fields": "number,short_description"
    }
    
    print("\n[*] Querying ServiceNow Incident Table...")
    response = requests.get(api_url, headers=headers, params=params, timeout=30)
    
    if response.status_code == 200:
        result = response.json().get("result", [])
        print(f"[+] Success! Fetched {len(result)} records:")
        for record in result:
            print(f"    - {record.get('number')}: {record.get('short_description')}")
    else:
        print(f"[!] API Request failed: {response.status_code} - {response.text}")

if __name__ == "__main__":
    main()
