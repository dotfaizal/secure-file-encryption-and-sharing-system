// DOM Elements
const processBtn = document.getElementById('process-btn');
const btnText = document.querySelector('.btn-text');
const loadingSpinner = document.getElementById('loading-spinner');
const fileInput = document.getElementById('file-input');
const fileInfo = document.getElementById('file-info');
const passwordInput = document.getElementById('password');
const cryptoForm = document.getElementById('crypto-form');
const resultSection = document.getElementById('result-section');
const resultMessage = document.getElementById('result-message');
const downloadBtn = document.getElementById('download-btn');

// Initialize the application
document.addEventListener('DOMContentLoaded', function() {
    setupEventListeners();
});

// Setup event listeners
function setupEventListeners() {
    // File input change
    fileInput.addEventListener('change', handleFileSelection);

    // Form submission
    cryptoForm.addEventListener('submit', handleFormSubmission);

    // Download button
    downloadBtn.addEventListener('click', handleDownload);
}

// Handle file selection
function handleFileSelection(event) {
    const file = event.target.files[0];
    if (file) {
        const fileSize = formatFileSize(file.size);
        fileInfo.textContent = `${file.name} (${fileSize})`;
        fileInfo.style.color = '#28a745';
    } else {
        fileInfo.textContent = 'No file selected';
        fileInfo.style.color = '#6c757d';
    }
}

// Format file size for display
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

// Handle form submission
function handleFormSubmission(event) {
    event.preventDefault();

    const file = fileInput.files[0];
    const password = passwordInput.value;
    const expiryHours = document.getElementById('expiry-hours').value;

    if (!file) {
        showResult('Please select a file to share.', 'error');
        return;
    }

    if (!password) {
        showResult('Please enter an encryption password.', 'error');
        return;
    }

    // Show loading state
    setLoadingState(true);

    // Process file via API for sharing
    processFile(file, password, 'encrypt', expiryHours);
}

// Process the file via API for sharing
async function processFile(file, password, operation, expiryHours) {
    try {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('password', password);
        formData.append('expiry_hours', expiryHours);

        const response = await fetch(`/api/encrypt`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || `HTTP ${response.status}: ${response.statusText}`);
        }

        // Get JSON response with sharing details
        const data = await response.json();
        showResult('File encrypted and shared successfully! Use the sharing details below.', 'success');
        showShareInfo(data.share_link, data.share_password, data.expires_at);

    } catch (error) {
        console.error('Processing error:', error);
        showResult(`Error sharing file: ${error.message}`, 'error');
    } finally {
        setLoadingState(false);
    }
}

// Set loading state
function setLoadingState(isLoading) {
    processBtn.disabled = isLoading;
    loadingSpinner.style.display = isLoading ? 'block' : 'none';
    btnText.style.opacity = isLoading ? '0.7' : '1';
}

// Show result message
function showResult(message, type) {
    resultMessage.textContent = message;
    resultMessage.className = `result-message ${type}`;
    resultSection.style.display = 'block';

    // Scroll to result
    resultSection.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

// Setup download functionality
function setupDownload(fileName, blob) {
    downloadBtn.style.display = 'inline-block';
    downloadBtn.onclick = () => {
        const url = URL.createObjectURL(blob);

        // Create temporary link and trigger download
        const a = document.createElement('a');
        a.href = url;
        a.download = fileName;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);

        // Clean up
        URL.revokeObjectURL(url);
    };
}

// Handle download button click (placeholder)
function handleDownload() {
    // This is handled in setupDownload function
}

// Show sharing information after encryption
function showShareInfo(shareLink, sharePassword, expiresAt) {
    const shareSection = document.createElement('div');
    shareSection.className = 'share-section';
    shareSection.innerHTML = `
        <div class="share-info">
            <h3>🔗 Sharing Information</h3>
            <div class="share-details">
                <div class="share-item">
                    <label>Share Link:</label>
                    <input type="text" value="${shareLink}" readonly id="shareLinkInput">
                    <button onclick="copyToClipboard('shareLinkInput')">Copy</button>
                </div>
                <div class="share-item">
                    <label>Share Password:</label>
                    <input type="text" value="${sharePassword}" readonly id="sharePasswordInput">
                    <button onclick="copyToClipboard('sharePasswordInput')">Copy</button>
                </div>
                <div class="share-item">
                    <label>Expires:</label>
                    <span>${new Date(expiresAt).toLocaleString(undefined, {
                        year: 'numeric',
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                        second: '2-digit',
                        timeZoneName: 'short'
                    })}</span>
                </div>
            </div>
            <div class="share-instructions">
                <p><strong>Instructions for recipient:</strong></p>
                <ol>
                    <li>Send the share link to the recipient</li>
                    <li>Separately share the password (don't include it in emails/SMS)</li>
                    <li>The recipient will need both to download and decrypt the file</li>
                    <li><strong>Note:</strong> This file can be downloaded up to 5 times before the link expires</li>
                </ol>
            </div>
        </div>
    `;

    resultSection.appendChild(shareSection);
}

// Copy text to clipboard
function copyToClipboard(elementId) {
    const element = document.getElementById(elementId);
    element.select();
    document.execCommand('copy');

    // Show feedback
    const button = element.nextElementSibling;
    const originalText = button.textContent;
    button.textContent = 'Copied!';
    button.style.background = '#28a745';

    setTimeout(() => {
        button.textContent = originalText;
        button.style.background = '';
    }, 2000);
}

// Utility function to reset form
function resetForm() {
    cryptoForm.reset();
    fileInfo.textContent = 'No file selected';
    fileInfo.style.color = '#6c757d';
    resultSection.style.display = 'none';
    downloadBtn.style.display = 'none';
    setLoadingState(false);

    // Remove any share sections
    const shareSections = document.querySelectorAll('.share-section');
    shareSections.forEach(section => section.remove());
}
