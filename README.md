# Sub Tracker

A local web app that reads subcontractor insurance certificates, business
licenses, certificates of incorporation, and W-9s, and keeps track of what is
current, expired, or missing. It runs entirely on your Mac: the model runs in
LM Studio, and no data leaves the machine. Calendar reminder links only send
anything when you click them.

Demo video: (link to come)

## Setup

1. Install [LM Studio](https://lmstudio.ai). In it, download
   **qwen/qwen3-vl-8b** (MLX, 4-bit, about 6 GB). Load the model and start the
   server on port 1234 (Developer or Model Server tab).
2. Get this repo, then double-click **Start Sub Tracker.command**. The first
   run sets up Python packages (Python 3 must be installed). The app opens at
   http://127.0.0.1:5050.

## Using it

- Upload a PDF, JPG, PNG, or HEIC. The model reads it (up to about 20 seconds).
- The review screen shows what was read next to the document. Highlighted
  fields could not be read. Edit anything, then Save or Cancel. Nothing is
  saved until you click Save.
- General liability shows Each occurrence and General aggregate as their own
  fields. Any other GL limits (med exp, products-completed ops, and so on) go in
  Other limits with their labels.
- The first tab, **Add a document and coverage**, has the upload and a grid of
  each subcontractor's W-9, general liability, workers' comp, and license or
  incorporation status, including what's missing.
- The **All documentation** tab lists every document on file with a link to
  its source and a Google Calendar link 45 days before each expiration. Click a
  column heading to sort; type in the search box to show one subcontractor.
- Each row has Archive and Delete. Archive hides the record and stops it
  counting toward coverage, but keeps it; "Show archived" lists archived
  records with a Restore button. Delete removes a record for good, after a
  confirm. The uploaded file is deleted with its last record.
- "Export summary (CSV)" on that tab downloads the current, expired, and
  missing list.

Your database and stored documents live in `data/`, which git ignores.

## Tests and accuracy

LM Studio must be running for both.

```
.venv/bin/python -m pytest tests          # spec tests T1-T6
.venv/bin/python scripts/accuracy.py      # R11 accuracy -> reports/accuracy-report-<model>.md
.venv/bin/python scripts/r12_timing.py    # R12: 3 documents incl. one scan, 20 s each
```

Timing depends on free memory. On a 16 GB Mac, close other apps first.

`mock_data/` holds the mock documents (all made up) and the answer key; see
its README.
