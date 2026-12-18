# AdmitFlow · Student inquiry automation

AdmitFlow helps a study-abroad adviser decide which inquiries to review first. An n8n form captures the student's question. A small Python classifier suggests a topic, and the desk prepares a reply for the adviser to edit. A second workflow counts overdue inquiries each morning.

**Local demo** · Python 3.9+ · SQLite · n8n 2.50.16 · No external AI service or API key

![The local desk showing three fictional students, two due follow-ups and an editable scholarship reply](docs/dashboard.png)

## Try it with three fictional students

1. Clone the repository or download and extract the ZIP.
2. On Windows, run **Start_Desk.bat**. On macOS or Linux, run `python3 backend/desk.py` from the project root. The desk uses only the Python standard library.
3. Open [the local desk](http://127.0.0.1:8765/) and select **Load examples**, then **Run follow-up check**. A fresh database shows three open inquiries and two due now.
4. Choose **Due now**, select a student and click **Remind in 24h**. Run the check again. One follow-up remains. The previous summary stays visible until you run another check.

**Save edits** keeps the reply locally. **Copy reply** copies the draft to the clipboard. The app never sends email or decides admission eligibility.

## Connect n8n

Keep the desk open. Install [Node.js 24](https://nodejs.org/en/download) and run **Start_n8n.bat** on Windows. On macOS or Linux, use the following command.

```sh
N8N_LISTEN_ADDRESS=127.0.0.1 GENERIC_TIMEZONE=Asia/Karachi npx n8n@2.50.16
```

Open [the n8n editor](http://localhost:5678/) and finish local account setup. In a new blank workflow, choose **Import from File** from the editor menu. Import each JSON file into its own workflow and save it. Both workflows start unpublished.

| Workflow | Run it manually | Expected result after clicking Refresh in AdmitFlow |
| --- | --- | --- |
| [01 · Student intake](workflows/01_Intake.json) | Choose **Try a sample inquiry** and execute twice. | One record for Sara Khan, classified under Documents. Existing edits survive the second run. |
| [02 · Daily follow-ups](workflows/02_Followups.json) | Choose **Check now** and execute. | The latest summary shows n8n as its source and counts open inquiries due by topic. |

For a live form example and troubleshooting, see the [demo guide](docs/demo.md).

## Workflow diagrams

### Intake and review

![A form or example enters n8n. The desk classifies the question, prepares a reply, sets a review time and saves one record for adviser review.](docs/intake.png)

The n8n review timer starts when the inquiry arrives. These are configurable demo values.

| Topic | Review within |
| --- | --- |
| Deadlines | 2 hours |
| Appointment | 4 hours |
| Funding | 12 hours |
| Documents, programs or general | 24 hours |

The dashboard's **New inquiry** shortcut bypasses n8n and always uses 24 hours. Intake matches repeat submissions by normalized name, email, destination and question. A new question creates a separate record.

### Daily follow-ups

![At 9 AM Pakistan time or on demand, n8n finds due inquiries, counts them by topic and updates the dashboard.](docs/followups.png)

Publish the second workflow for daily checks. The computer must be awake with both services running. The summary reads only record IDs, topics and due times. Closed inquiries drop out of future counts.

## Model and limitations

The [Python backend](backend/desk.py) trains a multinomial naive Bayes classifier from 40 handwritten English questions at startup. Unknown or ambiguous text can fall back to **General**. Replies come from editable templates in `ASK`. Real-world accuracy has not been evaluated. Review the topic and wording before using any draft.

The dashboard is a single-user local prototype without authentication or database encryption. Use fictional information only. The local SQLite file is excluded from Git. The supplied workflows expect n8n and Python on the same computer, with n8n running through npm.

## Tests

From the repository root, run the standard-library test suite against temporary databases.

```sh
python -m unittest discover -s tests -v
```

It covers classification examples, invalid inputs, review timers, duplicate submissions, saved edits, follow-up lifecycle, summaries and workflow structure. The [demo guide](docs/demo.md) covers the separate n8n integration check.
