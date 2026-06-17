# 🛡️ ServiceNow OAuth 2.0 Integration: Security & Setup Guide

A complete guide to configuring a secure, passwordless connection to ServiceNow using OAuth 2.0 in Python.

---

## 📖 Why Do We Need an Application Registry & Integration User?

ServiceNow enforces strict security boundaries to protect enterprise data. To connect an external script, ServiceNow requires two entities:

1. **OAuth Application Registry**: 
   Acts as the **identity card** for your Python application. It generates the `Client ID` and `Client Secret` which establish trust between the script and the instance.
2. **Dedicated Integration User**: 
   Acts as the **security context** for your API calls. Even when using passwordless tokens, ServiceNow needs to know *who* is performing the action to check Access Control Lists (ACLs) and permissions.

---

## 🔒 Security Best Practices & Standards

When integrating external scripts with ServiceNow, follow these strict security standards:

*   **Principle of Least Privilege**: Never use an `admin` account for integrations. Create a dedicated service account with only the minimum required roles (e.g., `snc_platform_rest_api_access` and specific table access like `itil_admin` or custom read/write roles).
*   **Web Service Access Only**: Ensure the integration user cannot log in to the ServiceNow graphical UI. This limits the attack surface of the account.
*   **Broadly Scoped OAuth Restriction**: To access global ServiceNow tables (like Incident or User), the Application Registry must be set to **Broadly Scoped** to prevent scope-restriction errors (`403 Access to unscoped api is not allowed`).
*   **No Plaintext Credentials**: Do not hardcode or commit usernames and passwords. Generate a long-lived `REFRESH_TOKEN` once, store it in a secure environment variable or vault, and delete the password credentials from your setup.

---

## ⚙️ Step-by-Step ServiceNow Configuration

> [!NOTE]
> Since I cannot log in to your instance directly due to security access controls, please follow these step-by-step instructions in your ServiceNow instance (`dev406423`).

### 👤 Part 1: Create the Dedicated Integration User
1. Log in to your ServiceNow instance as an Administrator.
2. In the navigation bar, search for **User Administration > Users** (or type `sys_user.list` in the filter navigator).
3. Click **New** and fill in the following fields:
   - **User ID**: `python_api_user`
   - **First Name**: `Python` | **Last Name**: `Integration`
   - **Password**: *Generate a strong password*
   - **Active**: Checked
   - **Web Service Access Only**: **Checked** *(Crucial: This blocks interactive browser login)*
4. Click **Submit** to save.
5. Open the user record you just created, scroll down to the **Roles** related list, click **Edit**, and add the following roles:
   - `snc_platform_rest_api_access` *(Allows making REST API requests)*
   - `itil` *(Required to read/write Incidents and Change Requests)*
6. Click **Save**.

---

### 🔑 Part 2: Create the OAuth Application Registry
1. Search for **System OAuth > Application Registry** in the filter navigator.
2. Click **New** and select **Create an OAuth API endpoint for external clients**.
3. Configure the following fields exactly as listed:
   - **Name**: `Python API Integration`
   - **Active**: Checked
   - **Client Secret**: *Leave blank to auto-generate, or enter a custom secret*
   - **Refresh Token Lifespan**: `8,640,000` seconds (100 days)
   - **Scope Restriction**: Change from *Securely Scoped* to **Broadly Scoped** *(Required to access Incident & User tables)*
   - **OAuth Application User**: Search for and select the user you created in Part 1 (`python_api_user`)
4. Click **Submit** or **Save**.
5. Re-open the record and copy the auto-generated **Client ID** and **Client Secret** (click the lock icon to view).

---

## 🛠️ Step-by-Step Local Python Setup

Once the ServiceNow configuration is complete, configure your local environment to go passwordless.

### Step 1: Initialize `.env`
Create a `.env` file in your root folder using [.env.example](file:///d:/Agentic%20AI%20Dev/TechStack/Project_Learn/SNOW_Integ/.env.example):
```env
SERVICENOW_INSTANCE=dev406423
CLIENT_ID=your_client_id_from_servicenow
CLIENT_SECRET=your_client_secret_from_servicenow
USERNAME=python_api_user
PASSWORD=user_password_from_part_1
```

### Step 2: Generate the Refresh Token
Run the one-time token generator to obtain a refresh token:
```powershell
snow\Scripts\python.exe OAuth_Integration\generate_tokens.py
```
This will fetch your tokens and display them on the terminal:
```text
[+] SUCCESS! Tokens generated:
ACCESS_TOKEN:  c43gAaSNA...
REFRESH_TOKEN: 7-OIXeA1anJul37AkdUWAmJSIHfedTJbAZpbOhxvhW8m0K51bPIuK5TPvh3CNneywiUcZkY_khlklBISEM2V9A
```

### Step 3: Transition to Passwordless Config
1. Open your `.env` file.
2. Add the refresh token line:
   ```env
   REFRESH_TOKEN=7-OIXeA1anJul37Akd...
   ```
3. **Delete/Remove the `USERNAME` and `PASSWORD` lines**. Your configuration is now completely passwordless!

### Step 4: Run the Passwordless Scripts
Test stand-alone reading of incidents:
```powershell
snow\Scripts\python.exe OAuth_Integration\access_with_refresh_token.py
```
Or run the complete CRUD lifecycle demo:
```powershell
snow\Scripts\python.exe OAuth_Integration\demo_client.py
```

---

## 💻 Step-by-Step Guide to Run the Python Files

Follow these precise steps to execute the files in your project directory:

### Step 1: Open Your Terminal
Open PowerShell or command prompt and navigate to the project root directory:
```powershell
cd "D:\Agentic AI Dev\TechStack\Project_Learn\SNOW_Integ"
```

### Step 2: Activate the Virtual Environment (Optional)
Before running, you can activate the local Python environment `snow`:
*   **In PowerShell**:
    ```powershell
    .\snow\Scripts\Activate.ps1
    ```
*   **In Windows Command Prompt (cmd)**:
    ```cmd
    .\snow\Scripts\activate.bat
    ```

Once activated, you can simply run scripts using `python` instead of specifying the full path.

### Step 3: Run the Token Generator (With Username/Password in `.env`)
Use this script first to fetch and register your refresh token:
```powershell
python OAuth_Integration\generate_tokens.py
```
*(If you did not activate the virtual environment, run: `snow\Scripts\python.exe OAuth_Integration\generate_tokens.py`)*

### Step 4: Run the Passwordless Scripts (With `REFRESH_TOKEN` in `.env`)
After removing your password credentials from `.env` and adding the `REFRESH_TOKEN`, run either script to verify passwordless operations:
*   **For incident fetching only**:
    ```powershell
    python OAuth_Integration\access_with_refresh_token.py
    ```
*   **For full CRUD operations demo (Create, Read, Update, Delete)**:
    ```powershell
    python OAuth_Integration\demo_client.py
    ```
