import os
from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
import vertexai
from vertexai.generative_models import GenerativeModel
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail
from PyPDF2 import PdfReader
import docx
from authlib.integrations.flask_client import OAuth

# --- Configuration ---
# Initialize Flask App
app = Flask(__name__)

# Add ProxyFix middleware to handle headers from Cloud Run's proxy
app.wsgi_app = ProxyFix(
    app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1
)

# Secret key is needed for session management
app.secret_key = os.getenv("FLASK_SECRET_KEY", os.urandom(24))
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB upload limit

# --- OAuth Configuration ---
oauth = OAuth(app)

# Google OAuth
oauth.register(
    name='google',
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

# Facebook OAuth
oauth.register(
    name='facebook',
    client_id=os.getenv("FACEBOOK_CLIENT_ID"),
    client_secret=os.getenv("FACEBOOK_CLIENT_SECRET"),
    api_base_url='https://graph.facebook.com/v17.0/',
    access_token_url='https://graph.facebook.com/v17.0/oauth/access_token',
    authorize_url='https://www.facebook.com/v17.0/dialog/oauth',
    client_kwargs={'scope': 'email public_profile'},
    userinfo_endpoint='me?fields=id,name,email,picture'
)

# --- Service Initialization (Vertex AI, SendGrid) ---
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT", "agentic-ai-poc-470410")
LOCATION = os.getenv("VERTEX_LOCATION", "us-central1")
MODEL_NAME = os.getenv("VERTEX_MODEL", "gemini-2.5-pro")
SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY")
SENDER_EMAIL = os.getenv("SENDER_EMAIL")

try:
    vertexai.init(project=PROJECT_ID, location=LOCATION)
    model = GenerativeModel(MODEL_NAME)
    print("✅ Vertex AI initialized successfully.")
except Exception as e:
    model = None
    print(f"⚠️ Vertex AI initialization failed: {e}")


# --- Helper Functions ---
def extract_text_from_file(file_stream, file_type) -> str:
    text = ""
    try:
        if file_type == "application/pdf":
            pdf_reader = PdfReader(file_stream)
            for page in pdf_reader.pages:
                text += page.extract_text() or ""
        elif file_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            doc = docx.Document(file_stream)
            for para in doc.paragraphs:
                text += para.text + "\n"
        else:
            text = file_stream.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"Error reading file content: {e}")
        return ""
    return text.strip()

def generate_summary(text: str) -> str:
    if not text: return "Cannot generate summary from empty text."
    if model is None: return "Model not initialized. Check Vertex AI setup."
    try:
        prompt = (f"Provide a crisp executive summary (120–200 words), then list 5–10 key points, and finally 3–5 action items for the following document:\n\n---\n\n{text}")
        resp = model.generate_content(prompt)
        return resp.text
    except Exception as e:
        print(f"Error generating summary: {e}")
        return f"Model generation error: {e}"

def send_email(recipient_email: str, subject: str, content: str) -> (bool, str):
    if not SENDGRID_API_KEY or not SENDER_EMAIL: return False, "Email service is not configured on the server."
    message = Mail(from_email=SENDER_EMAIL, to_emails=recipient_email, subject=subject, plain_text_content=content)
    try:
        sg = SendGridAPIClient(SENDGRID_API_KEY)
        response = sg.send(message)
        if response.status_code >= 200 and response.status_code < 300:
            return True, f"Email sent to {recipient_email}"
        else:
            return False, f"SendGrid error (Status {response.status_code}): {response.body}"
    except Exception as e:
        return False, f"SendGrid error: {e}"

# --- Flask Routes ---

# --- Authentication Routes ---
@app.route('/login')
def login():
    """Serves the login page."""
    return render_template('login.html')

@app.route('/authorize/<provider>')
def authorize(provider):
    """Redirect to the respective OAuth provider for authorization."""
    redirect_uri = url_for('callback', provider=provider, _external=True)
    return oauth.create_client(provider).authorize_redirect(redirect_uri)

@app.route('/callback/<provider>')
def callback(provider):
    """Handle OAuth callback, fetch user info, and store it in session."""
    client = oauth.create_client(provider)
    token = client.authorize_access_token()
    user_info = client.userinfo()
    
    # Normalize user data
    if provider == 'facebook':
        # Facebook provides picture URL differently
        user_info['picture'] = user_info.get('picture', {}).get('data', {}).get('url')

    session['user'] = user_info
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    """Clear user session and redirect to login page."""
    session.pop('user', None)
    return redirect(url_for('login'))

# --- Application Routes (Protected) ---
@app.route('/')
def index():
    """Serves the main application page if user is logged in."""
    if 'user' not in session:
        return redirect(url_for('login'))
    return render_template('index.html', user=session['user'])

@app.route('/analyze', methods=['POST'])
def analyze_document():
    """Handles document analysis; protected route."""
    if 'user' not in session:
        return jsonify({"error": "Unauthorized"}), 401
    
    if 'file' not in request.files: return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    email = request.form.get('email', session['user'].get('email'))

    if not email: return jsonify({"error": "Email is required"}), 400
    if file.filename == '': return jsonify({"error": "No file selected"}), 400

    filename = secure_filename(file.filename)
    text_content = extract_text_from_file(file.stream, file.mimetype)
    if not text_content: return jsonify({"error": "Could not extract text"}), 400

    summary = generate_summary(text_content)
    if "error" in summary.lower(): return jsonify({"error": summary}), 500
    
    email_subject = f"AI Analysis of your document: {filename}"
    success, message = send_email(email, email_subject, summary)
    
    return jsonify({
        "filename": filename, "summary": summary,
        "delivered_to": email, "email_status": message
    })

@app.route('/send-summary', methods=['POST'])
def send_summary_email():
    """Handles sending summary email; protected route."""
    if 'user' not in session:
        return jsonify({"error": "Unauthorized"}), 401
        
    data = request.get_json()
    email = data.get('email')
    summary = data.get('summary')
    if not email or not summary:
        return jsonify({"error": "Recipient and summary are required."}), 400
    
    success, message = send_email(email, "AI Document Summary", summary)
    if success:
        return jsonify({"message": message})
    else:
        return jsonify({"error": message}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)), debug=True)

