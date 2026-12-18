# AdmitFlow demo guide

Follow the [setup instructions](../README.md) first. Keep both local programs running and use fictional data.

## 1. Submit a question through n8n

In the intake workflow, open **Student inquiry form**. Start a test execution and open the test URL shown by the trigger while it is listening. Use the values below.

| Field | Example |
| --- | --- |
| Full name | Mona Ali |
| Email | mona@example.com |
| Destination | Italy |
| Question | What is the deadline for fall intake? |

Submit the form, then click **Refresh** in the [desk](http://127.0.0.1:8765/). Select Mona. The source should be n8n, the topic should be Deadlines, and the review time should be two hours after submission. The draft asks for the university and program so an adviser can verify the deadline.

Edit the draft and save. Submit the same details again in another test run. AdmitFlow should keep one record with the edited draft.

## 2. Run the morning check

Select **Load examples** on a fresh desk. Run **Check now** in the follow-up workflow. Refresh the desk and look for “2 due • Deadlines 1, Funding 1”. Closing one of those cases and executing the workflow again should bring the total down to one. The summary is a snapshot. Refreshing the page alone does not rerun the workflow.

## 3. Change one rule

In **Choose review time**, change the Funding value from 12 to 6 and save. Submit “Are there scholarships available?” using a different fictional address. The new record should have a six-hour timer. Existing timers remain unchanged.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The dashboard does not open | Check that Python 3.9+ is installed and port 8765 is free. Run `python backend/desk.py` from the project root to see errors. |
| n8n cannot reach the desk | Open the desk URL first. The HTTP nodes use 127.0.0.1. A cloud instance or Docker container has its own network environment. |
| A new record has a 24-hour timer | Test through the n8n form. The dashboard shortcut sets a fixed 24-hour timer. |
| The count is stale | Execute the follow-up workflow and click Refresh. For automatic runs, publish it and keep both processes running at 09:00 Asia/Karachi. |
| Loading examples does not reset their status | Loading is repeatable and preserves changes. Reopen the records or start with a fresh database. |

## Local data

Stop the desk with Ctrl+C before moving the database. Move `backend/inquiries.sqlite3` to a private backup folder to start fresh. The `DESK_DB` environment variable can point to a different SQLite path. Set `NO_BROWSER=1` to run without opening a browser. Keep data files, local configuration and n8n account details outside version control.
