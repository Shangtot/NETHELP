# NETHELP Instructor Demonstration

## Before the Demonstration

1. Start MySQL Server.
2. Open a terminal in the NETHELP folder.
3. Run `python app.py`.
4. Confirm the terminal displays `Running on http://10.23.78.85:5000`.
5. Open `http://10.23.78.85:5000/login` on the server computer.
6. Open the same URL on a second device connected to the same LAN.

The LAN IP can change. Replace `10.23.78.85` with the IPv4 address shown by `ipconfig` if necessary.

## Demonstration Accounts

Use an existing administrator account and approved OJT account. During the demonstration:

- Register or prepare one student account.
- Approve the student in the admin dashboard.
- Assign an approved account the `OJT` role.

## Demonstration Sequence

1. **Register:** Show the student registration form. Submit a pending account.
2. **Approve:** Log in as admin, open Pending Account Registrations, and approve the student.
3. **Login:** Log in as the student using School ID and password.
4. **Submit:** Create a technical assistance request with assistance type and location.
5. **List:** Show the request in the student dashboard with `Pending` status.
6. **Cancel:** Optionally demonstrate canceling a pending request, or keep it for the OJT workflow.
7. **OJT View:** Log in as OJT and open the submitted request.
8. **Accept:** Accept the request. It becomes `Accepted` and is assigned to the OJT.
9. **Conversation:** Send an OJT reply, then log in as the student and view the reply.
10. **Student Comment:** Send a student comment and verify the OJT can see it.
11. **Progress:** As OJT, mark the request `In Progress`.
12. **Complete:** Mark the request `Completed`.
13. **Notifications:** Log in as the student and confirm the status notifications.
14. **Mobile:** Repeat the login/dashboard check on a second phone or laptop on the LAN.

## Offline LAN Confirmation

NETHELP does not require public internet for normal LAN use. It requires:

- The server computer to remain powered on.
- MySQL Server to remain running.
- The Flask server to remain running.
- Client devices to share the same LAN or Wi-Fi network.

## Firewall Check

If another device cannot connect, run this as Administrator:

```powershell
New-NetFirewallRule -DisplayName "NETHELP Flask 5000" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow
```

Remove the rule after demonstration if it is not needed:

```powershell
Remove-NetFirewallRule -DisplayName "NETHELP Flask 5000"
```

## Final Verification Commands

From the project folder:

```powershell
python -m py_compile app.py
python test_workflows.py
```

The workflow test should print `Workflow tests passed`.
