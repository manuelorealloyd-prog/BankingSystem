# Banking System (Updated)

## Run locally (Windows PowerShell)

1. Open this folder in VS Code.
2. Open Terminal in VS Code.
3. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

4. Install packages:

   ```powershell
   pip install -r requirements.txt
   ```

5. Apply the database migration:

   ```powershell
   python manage.py migrate
   ```

6. Start the server:

   ```powershell
   python manage.py runserver
   ```

Open `http://127.0.0.1:8000/`.

## Updated routes

- `/staff/console/` — staff console
- `/dashboard/` — also opens the staff console
- `/customer/dashboard/` — customer dashboard

After login, staff users are sent to the staff console and regular users are sent to the customer dashboard.

## Notes

- Loan applications now require a supporting file and a term in months.
- When staff approves an application, the system creates the loan and repayment schedule and records the disbursement as a deposit into the customer's savings account.
- Customers without a savings account are automatically given one when their dashboard is opened.
- Keep the `db.sqlite3` and `media` folder if you want to preserve existing local records and uploaded documents.
