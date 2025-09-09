# AI Document Analyzer (Vertex AI + FastAPI + Cloud Run)

An API that accepts a document upload, analyzes it with Google Vertex AI (Gemini), and emails the results to the user.

## Features
- Upload **PDF / DOCX / TXT**
- Modes: **summary** (default) or **keypoints**
- Emails the output using **SendGrid**
- Deployed on **Cloud Run**, uses **Vertex AI**

---

## 1) Local Setup

### Prerequisites
- Python 3.11
- A Google Cloud project with Vertex AI enabled
- Application Default Credentials (ADC) on your machine
- A SendGrid account & API key

### Create and activate venv (optional)
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
```

### Install deps
```bash
pip install -r requirements.txt
```

### Auth to GCP and set env
```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
export VERTEX_LOCATION=us-central1
export VERTEX_MODEL=gemini-1.5-pro-002
export SENDGRID_API_KEY=YOUR_SENDGRID_API_KEY
export SENDER_EMAIL=your-verified-sender@example.com
```

### Run locally
```bash
uvicorn main:app --reload --port 8080
```

Test:
```bash
curl -X POST "http://localhost:8080/analyze" \
  -F "file=@/path/to/sample.pdf" \
  -F "email=user@example.com" \
  -F "mode=summary"
```

---

## 2) Deploy to Cloud Run

### Build container
```bash
gcloud builds submit --tag gcr.io/$GOOGLE_CLOUD_PROJECT/ai-doc-agent
```

### Deploy
```bash
gcloud run deploy ai-doc-agent \
  --image gcr.io/$GOOGLE_CLOUD_PROJECT/ai-doc-agent \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,VERTEX_LOCATION=us-central1,VERTEX_MODEL=gemini-1.5-pro-002,SENDGRID_API_KEY=YOUR_SENDGRID_API_KEY,SENDER_EMAIL=your-verified-sender@example.com
```

> Note: Replace env var values where appropriate.

---

## 3) API

- `GET /health` — health and config
- `POST /analyze` — multipart form-data
  - `file`: the document (PDF/DOCX/TXT)
  - `email`: destination email
  - `mode`: `summary` or `keypoints` (optional, default `summary`)

**Response:**
```json
{
  "delivered_to": "user@example.com",
  "mode": "summary",
  "model": "gemini-1.5-pro-002",
  "approx_input_chars": 42120
}
```

---

## 4) Notes & Tips

- For large files, the service truncates at `MAX_CHARS` (env; default ~120k chars).
- If you want HTML emails, change `plain_text_content` to `html_content` in `send_email()`.
- To add **Cloud Storage** uploads, you can save `file` to GCS and include the link in the email.
- For **QA/RAG**, index docs in a vector DB (e.g., Vertex AI Matching Engine) and retrieve relevant chunks before generation.
- If Cloud Run gives "permission denied" on Vertex, ensure your service account has `Vertex AI User` role.

---

## 5) Troubleshooting

- **Model/region errors**: Ensure `VERTEX_LOCATION` matches a region where Gemini is available.
- **SendGrid 403**: Verify sender domain in SendGrid.
- **Auth**: On Cloud Run, the default service account needs permission `roles/aiplatform.user`.

---

## License
MIT
