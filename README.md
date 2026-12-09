
# NETHELP
## OJT Service Request and Assistance Management System

NETHELP is a LAN-based web application that allows students and instructors to request technical assistance from OJT personnel without visiting the OJT laboratory.

Users can submit requests, provide their location, track request status, and communicate through request comments.

The system can be accessed using a computer, laptop, or mobile phone connected to the same school network.

---

## Features

- User login using School ID
- Submit technical assistance requests
- Select assistance type
- Provide building, floor, and room
- Track request status
- Cancel pending requests
- OJT request management
- Accept and update requests
- Comments and replies
- Responsive design for computers and mobile phones

## Technologies Used

- HTML
- CSS
- JavaScript
- Python 3.11
- Flask
- MySQL 8.4
- MySQL Connector for Python

## Required Software

Install the following:

1. Python 3.11
2. MySQL Server 8.4
3. MySQL Workbench
4. Visual Studio Code
5. Git

## Project Structure

```text
NETHELP/
│
├── app.py
├── database.py
├── test_db.py
├── requirements.txt
├── README.md
├── .gitignore
├── .env
│
├── templates/
│
├── static/
│   ├── css/
│   └── js/
│
└── venv/
```

## Installation Guide

### 1. Clone the repository

```powershell
git clone https://github.com/Shangtot/NETHELP.git
```

### 2. Open the project folder

```powershell
cd NETHELP
```

### 3. Create a virtual environment

```powershell
py -3.11 -m venv venv
```

### 4. Activate the virtual environment

```powershell
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate again.

### 5. Install required packages

```powershell
python -m pip install -r requirements.txt
```

## Database Setup

1. Open MySQL Workbench.
2. Connect to your MySQL Server.
3. Create the database named `nethelp`.
4. Run the database SQL script provided in the project.

The database contains these main tables:

- users
- requests
- comments

## Environment Configuration

Create a `.env` file in the project root:

```env
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=YOUR_MYSQL_PASSWORD
DB_NAME=nethelp
```

Replace `YOUR_MYSQL_PASSWORD` with your MySQL password.

Never upload `.env` to GitHub.

## How to Run NETHELP

### 1. Activate the virtual environment

```powershell
.\venv\Scripts\Activate.ps1
```

### 2. Start the Flask application

```powershell
python app.py
```

The app listens on all network interfaces. The terminal will display both the local URL and a LAN URL.

### 3. Open the application

On the server computer, open:

http://127.0.0.1:5000

## Access Through the School LAN

1. Connect the server computer to the school network.
2. Find the server computer's local IP address with `ipconfig`.
3. Start Flask with `python app.py`; it automatically listens on `0.0.0.0:5000`.
4. Allow TCP port `5000` through Windows Defender Firewall if the client cannot connect.
5. Other devices connected to the same LAN can open:

```text
http://SERVER-IP-ADDRESS:5000
```

The verified address for the current server setup is:

```text
http://10.23.78.85:5000
```

DHCP may assign a different IP later. Recheck it with `ipconfig` and update this URL.

Phones and computers must be connected to the same school network. This server address is local to the network and may change if DHCP assigns a new IP.

## Automated Workflow Test

The workflow test creates temporary student and OJT accounts, a request, student/OJT comments, and then removes the test data:

```powershell
python test_workflows.py
```

A successful run prints `Workflow tests passed`.

## Instructor Demonstration

Use [INSTRUCTOR_DEMO.md](INSTRUCTOR_DEMO.md) for the complete preparation and presentation sequence.

## Demonstration Sequence

1. Register a student account and wait for administrator approval.
2. Approve the student from the admin dashboard.
3. Log in as the student and submit a technical assistance request.
4. Log in as an approved OJT account.
5. Open the request, accept it, and mark it in progress.
6. Exchange comments between the student and OJT detail pages.
7. Mark the request completed.
8. Log in again as the student to confirm the final status and notification.

## Important Notes

- The MySQL Server must be running.
- The Flask application must be running.
- Internet access is not required for local school network access.
- The server computer must remain on while users access NETHELP.
- Do not share your `.env` file or database password.
