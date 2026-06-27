from flask import Flask, request, send_file, jsonify, session, redirect, url_for, render_template_string
from flask_cors import CORS
from flask_session import Session
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import hashes, padding
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
import sqlite3
import os
import tempfile
import secrets
import uuid
from datetime import datetime, timedelta
import base64

app = Flask(__name__,
            static_folder=os.getcwd(),  # Serve static files from current directory
            static_url_path='')         # Serve at root path
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max file size

# Use persistent upload folder for production, temp for development
if os.environ.get('FLASK_ENV') == 'production':
    # Create uploads directory in production
    upload_dir = os.path.join(os.getcwd(), 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    app.config['UPLOAD_FOLDER'] = upload_dir
else:
    app.config['UPLOAD_FOLDER'] = tempfile.gettempdir()

# Initialize extensions
CORS(app, origins=["https://encrypt-decrypt-files.onrender.com", "http://localhost:5000"])
Session(app)

# Database setup
DATABASE = 'file_sharing.db'

def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('''
            CREATE TABLE IF NOT EXISTS shared_files (
                id TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                encrypted_filename TEXT NOT NULL,
                share_password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP,
                download_count INTEGER DEFAULT 0,
                max_downloads INTEGER DEFAULT 1
            )
        ''')
        db.commit()

# Initialize database on startup
init_db()

def derive_key(password, salt=None):
    """Derive encryption key from password using PBKDF2"""
    if salt is None:
        salt = secrets.token_bytes(16)  # Generate random salt

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100000,
        backend=default_backend()
    )
    key = kdf.derive(password.encode())
    return key, salt

def encrypt_file(file_data, password, original_filename=""):
    """Encrypt file data using AES-256-CBC"""
    try:
        key, salt = derive_key(password)

        # Generate random IV
        iv = secrets.token_bytes(16)

        # Store original filename length and name (for decryption)
        filename_bytes = original_filename.encode('utf-8')
        filename_length = len(filename_bytes).to_bytes(4, 'big')  # 4 bytes for length

        # Combine filename info with file data
        metadata = filename_length + filename_bytes
        data_to_encrypt = metadata + file_data

        # Pad the data
        padder = padding.PKCS7(128).padder()
        padded_data = padder.update(data_to_encrypt) + padder.finalize()

        # Encrypt
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
        encryptor = cipher.encryptor()
        encrypted_data = encryptor.update(padded_data) + encryptor.finalize()

        # Combine salt + iv + encrypted data
        return salt + iv + encrypted_data

    except Exception as e:
        raise Exception(f"Encryption failed: {str(e)}")

def decrypt_file(encrypted_data, password):
    """Decrypt file data using AES-256-CBC"""
    try:
        if len(encrypted_data) < 32:  # salt(16) + iv(16) minimum
            raise Exception("Invalid encrypted file format")

        # Extract salt, iv, and encrypted data
        salt = encrypted_data[:16]
        iv = encrypted_data[16:32]
        ciphertext = encrypted_data[32:]

        # Derive key from password and salt
        key, _ = derive_key(password, salt)

        # Decrypt
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        padded_data = decryptor.update(ciphertext) + decryptor.finalize()

        # Unpad the data
        unpadder = padding.PKCS7(128).unpadder()
        decrypted_data = unpadder.update(padded_data) + unpadder.finalize()

        # Extract filename from decrypted data
        if len(decrypted_data) < 4:
            raise Exception("Invalid decrypted data format")

        filename_length = int.from_bytes(decrypted_data[:4], 'big')
        if len(decrypted_data) < 4 + filename_length:
            raise Exception("Invalid filename data")

        original_filename = decrypted_data[4:4+filename_length].decode('utf-8')
        file_data = decrypted_data[4+filename_length:]

        return file_data, original_filename

    except Exception as e:
        raise Exception(f"Decryption failed: {str(e)}. Please check your password.")

@app.route('/api/encrypt', methods=['POST'])
def encrypt():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        password = request.form.get('password')
        expiry_hours = int(request.form.get('expiry_hours', 24))  # Default 24 hours

        if not password:
            return jsonify({'error': 'Password is required'}), 400

        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Read file data
        file_data = file.read()

        # Generate unique share ID
        share_id = str(uuid.uuid4())

        # Create share password (separate from encryption password)
        share_password = secrets.token_urlsafe(16)

        # Encrypt the data with the user-provided password
        encrypted_data = encrypt_file(file_data, password, file.filename)

        # Save encrypted file with share ID as filename
        encrypted_filename = f"{share_id}.bin"
        encrypted_filepath = os.path.join(app.config['UPLOAD_FOLDER'], encrypted_filename)

        with open(encrypted_filepath, 'wb') as f:
            f.write(encrypted_data)

        # Calculate expiry time in UTC
        expires_at = datetime.utcnow() + timedelta(hours=expiry_hours)

        # Store file metadata in database
        db = get_db()
        db.execute('''
            INSERT INTO shared_files
            (id, original_filename, encrypted_filename, share_password, expires_at, max_downloads)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (share_id, file.filename, encrypted_filename, share_password, expires_at, 5))
        db.commit()

        # Generate shareable link - handle both HTTP and HTTPS
        scheme = request.headers.get('X-Forwarded-Proto', request.scheme)
        base_url = f"{scheme}://{request.host}"
        share_link = f"{base_url}/share/{share_id}"

        return jsonify({
            'success': True,
            'share_link': share_link,
            'share_password': share_password,
            'expires_at': expires_at.isoformat(),
            'message': 'File encrypted successfully! Share the link and password with the recipient.'
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/decrypt', methods=['POST'])
def decrypt():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        password = request.form.get('password')

        if not password:
            return jsonify({'error': 'Password is required'}), 400

        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Read encrypted file data
        encrypted_data = file.read()

        # Decrypt the data
        try:
            decrypted_data, original_filename = decrypt_file(encrypted_data, password)
        except Exception as e:
            return jsonify({'error': str(e)}), 400

        # Save decrypted file temporarily with proper extension
        _, ext = os.path.splitext(original_filename)
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext if ext else '')
        temp_file.write(decrypted_data)
        temp_file.close()

        # Use the original filename from the encrypted data
        download_name = original_filename

        # Determine MIME type based on file extension
        _, ext = os.path.splitext(download_name.lower())
        mime_types = {
            '.txt': 'text/plain',
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.zip': 'application/zip',
            '.rar': 'application/x-rar-compressed'
        }
        mimetype = mime_types.get(ext, 'application/octet-stream')

        return send_file(
            temp_file.name,
            as_attachment=True,
            download_name=download_name,
            mimetype=mimetype
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/share/<share_id>', methods=['GET', 'POST'])
def share_page(share_id):
    db = get_db()
    file_record = db.execute('SELECT * FROM shared_files WHERE id = ?', (share_id,)).fetchone()

    if not file_record:
        return render_template_string('''
        <!DOCTYPE html>
        <html>
        <head>
            <title>File Not Found</title>
            <style>
                body { font-family: Arial, sans-serif; text-align: center; padding: 50px; }
                .error { color: #dc3545; }
            </style>
        </head>
        <body>
            <h1 class="error">File Not Found</h1>
            <p>The shared file link is invalid or has expired.</p>
        </body>
        </html>
        '''), 404

    # Check if link has expired
    if datetime.fromisoformat(file_record['expires_at']) < datetime.utcnow():
        return render_template_string('''
        <!DOCTYPE html>
        <html>
        <head>
            <title>Link Expired</title>
            <style>
                body { font-family: Arial, sans-serif; text-align: center; padding: 50px; }
                .error { color: #dc3545; }
            </style>
        </head>
        <body>
            <h1 class="error">Link Expired</h1>
            <p>This shared file link has expired.</p>
        </body>
        </html>
        '''), 410

    if request.method == 'POST':
        share_password = request.form.get('share_password')
        encryption_password = request.form.get('encryption_password')

        if share_password != file_record['share_password']:
            return render_template_string('''
            <!DOCTYPE html>
            <html>
            <head>
                <title>Secure File Download</title>
                <style>
                    body { font-family: Arial, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); margin: 0; padding: 20px; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
                    .container { background: white; padding: 40px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); max-width: 500px; width: 100%; }
                    .error { color: #dc3545; margin-bottom: 20px; }
                    form { display: flex; flex-direction: column; gap: 20px; }
                    input { padding: 12px; border: 2px solid #dee2e6; border-radius: 8px; font-size: 16px; }
                    button { background: #dc3545; color: white; border: none; padding: 12px; border-radius: 8px; font-size: 16px; cursor: pointer; }
                    button:hover { background: #c82333; }
                </style>
            </head>
            <body>
                <div class="container">
                    <h1>Secure File Download</h1>
                    <p><strong>File:</strong> {{ file_record['original_filename'] }}</p>
                    <p><strong>Expires:</strong> {{ file_record['expires_at'] }}</p>
                    <div class="error">Incorrect sharing password. Please try again.</div>
                    <form method="post">
                        <input type="password" name="share_password" placeholder="Enter sharing password" required>
                        <input type="password" name="encryption_password" placeholder="Enter encryption password" required>
                        <button type="submit">Download File</button>
                    </form>
                </div>
            </body>
            </html>
            ''', file_record=file_record)

        # Passwords correct - allow download
        return redirect(url_for('download_shared_file', share_id=share_id, share_password=share_password, encryption_password=encryption_password))

    # GET request - show password form
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Secure File Download</title>
        <style>
            body { font-family: Arial, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); margin: 0; padding: 20px; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
            .container { background: white; padding: 40px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); max-width: 500px; width: 100%; }
            form { display: flex; flex-direction: column; gap: 20px; }
            input { padding: 12px; border: 2px solid #dee2e6; border-radius: 8px; font-size: 16px; }
            button { background: linear-gradient(135deg, #28a745 0%, #20c997 100%); color: white; border: none; padding: 12px; border-radius: 8px; font-size: 16px; cursor: pointer; }
            button:hover { transform: translateY(-2px); box-shadow: 0 5px 15px rgba(40,167,69,0.4); }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🔒 Secure File Download</h1>
            <p><strong>File:</strong> {{ file_record['original_filename'] }}</p>
            <p><strong>Expires:</strong> {{ file_record['expires_at'] }}</p>
            <p>You need both passwords to download this file:</p>
            <ul style="text-align: left; margin: 10px 0;">
                <li><strong>Sharing Password:</strong> Provided by the person who shared the file</li>
                <li><strong>Encryption Password:</strong> The original password used to encrypt the file</li>
            </ul>
            <form method="post">
                <input type="password" name="share_password" placeholder="Enter sharing password" required>
                <input type="password" name="encryption_password" placeholder="Enter encryption password" required>
                <button type="submit">Download File</button>
            </form>
        </div>
    </body>
    </html>
    ''', file_record=file_record)

@app.route('/download/<share_id>/<share_password>/<encryption_password>')
def download_shared_file(share_id, share_password, encryption_password):
    db = get_db()
    file_record = db.execute('SELECT * FROM shared_files WHERE id = ? AND share_password = ?',
                           (share_id, share_password)).fetchone()

    if not file_record:
        return jsonify({'error': 'Invalid share link or password'}), 404

    # Check if link has expired
    if datetime.fromisoformat(file_record['expires_at']) < datetime.utcnow():
        return jsonify({'error': 'Link has expired'}), 410

    # Check download count
    if file_record['download_count'] >= file_record['max_downloads']:
        return jsonify({
            'error': f'Download limit exceeded. This file has been downloaded {file_record["download_count"]} times (maximum: {file_record["max_downloads"]})'
        }), 429

    # Get the encrypted file
    encrypted_filepath = os.path.join(app.config['UPLOAD_FOLDER'], file_record['encrypted_filename'])

    if not os.path.exists(encrypted_filepath):
        return jsonify({'error': 'File not found on server'}), 404

    with open(encrypted_filepath, 'rb') as f:
        encrypted_data = f.read()

    try:
        # Decrypt the file
        decrypted_data, original_filename = decrypt_file(encrypted_data, encryption_password)

        # Update download count
        db.execute('UPDATE shared_files SET download_count = download_count + 1 WHERE id = ?', (share_id,))
        db.commit()

        # Create temporary file for download
        _, ext = os.path.splitext(original_filename)
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext if ext else '')
        temp_file.write(decrypted_data)
        temp_file.close()

        # Determine MIME type
        _, ext = os.path.splitext(original_filename.lower())
        mime_types = {
            '.txt': 'text/plain', '.pdf': 'application/pdf', '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.gif': 'image/gif',
            '.zip': 'application/zip', '.rar': 'application/x-rar-compressed'
        }
        mimetype = mime_types.get(ext, 'application/octet-stream')

        return send_file(
            temp_file.name,
            as_attachment=True,
            download_name=original_filename,
            mimetype=mimetype
        )

    except Exception as e:
        return jsonify({'error': f'Decryption failed: {str(e)}'}), 400

@app.route('/')
def index():
    """Serve the main frontend application"""
    try:
        with open('index.html', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return "Frontend not found", 404

@app.route('/styles.css')
def serve_css():
    """Serve the CSS file"""
    try:
        with open('styles.css', 'r', encoding='utf-8') as f:
            return f.read(), 200, {'Content-Type': 'text/css'}
    except FileNotFoundError:
        return "CSS not found", 404

@app.route('/script.js')
def serve_js():
    """Serve the JavaScript file"""
    try:
        with open('script.js', 'r', encoding='utf-8') as f:
            return f.read(), 200, {'Content-Type': 'application/javascript'}
    except FileNotFoundError:
        return "JavaScript not found", 404

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy'})

if __name__ == '__main__':
    # Get port from environment (Render provides PORT)
    port = int(os.environ.get('PORT', 5000))

    print(f"Starting server on port {port}")

    # Always run in production mode for deployment
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
