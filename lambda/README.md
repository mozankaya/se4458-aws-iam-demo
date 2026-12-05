# lambda/ – Report generator (code: Ozan, role and deployment: Emir)

`handler.py` writes a timestamped report file to the bucket given in the event. Its code contains no AWS keys; it gets its permissions only from its execution role.

- Handler: `handler.handler`
- Runtime: Python 3.12
- Event: `{"bucket": "<bucket name>"}`
- Returns: `{"ok": true, "key": "auto-report-....txt", "message": ...}` or `{"ok": false, "error_code": "AccessDenied", "message": ...}`

The app keeps the returned `key`, so in scenario 3 the analyst reads exactly the report the Lambda wrote.

Execution role (Emir): `s3:PutObject` on the reports bucket only, plus `AWSLambdaBasicExecutionRole` for logs. Terraform zips this folder and deploys it.

Demo (triggered from the app with the Developer role): writing to reports succeeds (scenario 1), writing to dev returns AccessDenied (scenario 2).
