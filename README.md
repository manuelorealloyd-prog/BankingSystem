# Banking System

A web-based Banking Management System developed using **Python, Django, and MySQL**. This system provides customers and staff with tools to manage banking operations, savings accounts, financial transactions, loan applications, repayments, and financial reports.

## Developers

This project was developed by:

| No. | Name                 | Role      |
| --- | -------------------- | --------- |
| 1   | Trizthan Gulane      | Developer |
| 2   | Lloyd Manuel R. Orea | Developer |
| 3   | Brix Grande          | Developer |
| 4   | Irene Bendanillo     | Developer |
| 5   | Marymae Apilan       | Developer |
|     |                      |           |

## Features

### 1. User and Account Management

- User authentication and login
- Customer and staff access
- Customer profile management
- Customer identification document uploads
- Savings account management

### 2. Savings Management

- Savings account balance monitoring
- Deposit and withdrawal transactions
- Daily savings interest calculation
- Transaction history
- Account balance tracking

### 3. Money Transfers

- Internal bank transfers
- External bank transfers
- E-wallet transfers
- Transfers between personal savings accounts
- Transaction validation and reference numbers

### 4. Loan Management

- Loan application submission
- Loan amount and term selection
- Supporting document uploads
- Loan eligibility assessment
- Credit score and income assessment
- Staff loan application review
- Loan approval and rejection
- Loan disbursement
- Automatic repayment schedule generation
- Loan installment payments
- Outstanding loan balance monitoring

### 5. Notifications

- Loan application notifications
- Approval and rejection notifications
- Email notifications
- SMS notification records
- Loan payment reminders
- Overdue payment alerts

### 6. Staff Management

- Staff dashboard and console
- Customer account management
- Deposit request approval and rejection
- Loan application review
- Financial activity monitoring

### 7. Reports and Audit Management

- Financial reports
- Transaction reports
- Loan reports
- PDF report generation
- Excel report export
- Banking activity audit logs
- Database backup and restore verification

## Technologies Used

| Technology | Purpose                    |
| ---------- | -------------------------- |
| Python     | Main programming language  |
| Django     | Backend web framework      |
| MySQL      | Main database              |
| SQLite     | Alternative local database |
| HTML       | Web page structure         |
| CSS        | Web page styling           |
| JavaScript | Frontend interactions      |
| ReportLab  | PDF generation             |
| OpenPyXL   | Excel file generation      |

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/manuelorealloyd-prog/BankingSystem.git
```

### 2. Navigate to the Project Folder

```bash
cd BankingSystem
```

### 3. Create a Virtual Environment

```bash
py -m venv venv
```

### 4. Activate the Virtual Environment

```powershell
.\venv\Scripts\Activate.ps1
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure the Database

The project supports SQLite and MySQL.

For MySQL, configure the following environment variables:

- `USE_MYSQL`
- `MYSQL_DATABASE`
- `MYSQL_USER`
- `MYSQL_PASSWORD`
- `MYSQL_HOST`
- `MYSQL_PORT`

Make sure your MySQL server is running and the database is configured.

### 7. Apply Database Migrations

```bash
python manage.py migrate
```

### 8. Create an Administrator Account

```bash
python manage.py createsuperuser
```

### 9. Run the Development Server

```bash
python manage.py runserver
```

### 10. Open the Application

Visit:

```text
http://127.0.0.1:8000/
```

## Project Purpose

This Banking Management System was developed as an academic group project to demonstrate our knowledge of web development, Python programming, database management, and financial transaction processing.

---

**Banking System - Group Development Project**
