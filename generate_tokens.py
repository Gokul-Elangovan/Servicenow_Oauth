import os
import requests
from dotenv import load_dotenv

def main():
    # Load env vars, overriding any existing system environment variables (like USERNAME)
    load_dotenv(override=True)
    
    instance = os.getenv("SERVICENOW_INSTANCE")
    client_id = os.getenv("CLIENT_ID")
    client_secret = os.getenv("CLIENT_SECRET")
    username = os.getenv("USERNAME")
    password = os.getenv("PASSWORD")
    
    if not all([instance, client_id, client_secret, username, password]):
        print("[!] Error: Missing required environment variables in .env.")
        print("Please ensure SERVICENOW_INSTANCE, CLIENT_ID, CLIENT_SECRET, USERNAME, and PASSWORD are set.")
        return

    token_url = f"https://{instance}.service-now.com/oauth_token.do"
    
    print(f"[*] Sending token request to: {token_url}")
    print(f"[*] Using Username: {username}")
    
    payload = {
        "grant_type": "password",
        "client_id": client_id,
        "client_secret": client_secret,
        "username": username,
        "password": password
    }
    
    response = requests.post(token_url, data=payload, timeout=30)
    
    print(f"[*] Response Status Code: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print("\n[+] SUCCESS! Tokens generated:")
        print(f"ACCESS_TOKEN:  {data.get('access_token')}")
        print(f"REFRESH_TOKEN: {data.get('refresh_token')}")
        print("\nSave this REFRESH_TOKEN to your .env file and remove USERNAME and PASSWORD.")
    else:
        print(f"\n[!] Failed to generate tokens: {response.text}")

if __name__ == "__main__":
    main()
