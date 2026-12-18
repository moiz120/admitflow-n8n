# Optional integrations

AdmitFlow runs offline by default. Use fictional examples in this single-user demo. Configure Groq, Google, both or neither. The integrations are independent.

## Try the new review screen offline

Open **New inquiry** and enter Zara Ali, `zara@example.com`, Germany and the following question.

> Mera BS in AI complete hai, CGPA 3.1/4 hai aur budget PKR 35 lakh hai. Kya Fall 2027 ke liye scholarship mil sakti hai?

The desk should identify Funding and show four snippets from the question. The local draft asks whether the budget includes accommodation and how long it must cover. Review the text and click **Save edits**. The snippets are pattern matches. A degree mentioned in a question may be a target degree rather than an earned qualification.

## 1. Review a Groq suggestion

1. Obtain your own key from the [Groq console](https://console.groq.com/keys). Keep it private. Do not paste it into a workflow, support message or GitHub.
2. Stop a running desk with Ctrl+C. Open a terminal in the project folder and run `python backend/desk.py --groq` (on Windows you can use `py -3 backend/desk.py --groq`). Enter the key at the hidden prompt. Press Enter without a key to stay offline. The desk also accepts an existing `GROQ_API_KEY` environment variable.
3. Select an inquiry and click **Suggest with Groq**. Check the displayed destination and message. The app omits the separate name and email fields and masks common email addresses and long phone numbers. It cannot reliably remove private information embedded in free text. If anything sensitive remains, close the preview.
4. **Request suggestion** sends the previewed text to Groq. This may consume API credits. A failed request leaves the current draft intact. The service receives no request when you load examples or run workflow 01.
5. Check the proposed topic, quoted details and wording. **Keep current draft** discards the suggestion. **Use suggestion** replaces only the editor contents and topic. **Save edits** persists them. The existing review deadline stays fixed.

The backend uses [Groq structured outputs](https://console.groq.com/docs/structured-outputs) with `openai/gpt-oss-20b`. Model responses can be wrong even when the format is valid. Check dates, fees and other claims independently. The app stores neither the key nor the unaccepted suggestion in SQLite.

## 2. Configure Google Sheets and Gmail drafts

Workflow 03 runs manually. It takes **one** approved inquiry per run, updates a spreadsheet, creates an unsent Gmail draft and reports success to the desk. It does not require Groq.

1. Create a private test spreadsheet. Name its tab **Inquiries** and paste the following tab-separated header line into A1.

```text
InquiryID	Name	Email	Destination	Topic	ReviewBy
```

2. Start the desk and your local n8n editor. Import [03_Google_Export.json](../workflows/03_Google_Export.json) into a new workflow. Keep it unpublished.
3. In **Update inquiries sheet**, connect your own Google Sheets OAuth credential. For self-hosted n8n, follow [n8n's OAuth instructions](https://docs.n8n.io/integrations/builtin/credentials/google/oauth-single-service/). Select the spreadsheet and check that the tab is Inquiries, the match field is InquiryID and the six mappings are present. Keep the cell input mode set to RAW.
4. In **Create Gmail draft**, connect a Gmail OAuth credential for a test account. Verify the resource is Draft and the operation is Create. Leave the recipient, subject and body expressions in place.
5. In the desk, select a fictional inquiry, check the recipient and save your edited reply. Choose **Approve for export**. Approval queues the saved version locally. Editing or closing a queued inquiry cancels approval. **Cancel approval** removes it from the queue.
6. In n8n, execute the entire workflow once. Click **Refresh** in the desk. Verify **Draft created**, one matching row in Sheets and one unsent item in Gmail Drafts. Running the workflow again with an empty queue should stop before either Google node.

The spreadsheet receives a stable inquiry ID, name, email, destination, topic and follow-up time. Gmail receives the recipient, subject and saved body. The original question is not a separate exported field. A local edit or deletion does not update or remove an existing Gmail draft or spreadsheet row. Approving a changed reply can create a second draft for the same inquiry.

### If a run stops midway

An inquiry marked **Processing** is locked to avoid exporting it twice. Stop the failed run and check Gmail Drafts and the spreadsheet before trying again.

- If the draft exists, choose **I found the Gmail draft** to reconcile the desk without creating another draft.
- If it does not exist, choose **Reset stalled export**. Correct the failed node, review the reply, approve it again and run the entire workflow. The sheet uses InquiryID to update an existing row.
- Avoid replaying the Gmail node on its own. It bypasses the queue check.

## Verification scope

The offline tests check local extraction, redaction, simulated Groq responses, approval, concurrent claims, recovery and workflow structure. The n8n test used simulated Sheets and Gmail steps. Live credentials and delivery have not been tested. Keep the service on loopback and store credentials only in your local configuration or n8n credential store.
