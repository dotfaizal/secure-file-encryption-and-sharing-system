#!/usr/bin/env python3
"""
Quick test of the complete sharing workflow
"""

import webbrowser
import time
import os

def test_sharing_flow():
    print("🧪 Testing Complete File Sharing Workflow")
    print("=" * 50)

    # Check if test file exists
    if not os.path.exists('test_file.txt'):
        print("❌ test_file.txt not found. Creating it...")
        with open('test_file.txt', 'w') as f:
            f.write("This is a test file for the secure sharing system.\nIt contains sample content to verify encryption and decryption.")
        print("✅ Created test_file.txt")

    print("\n📋 Manual Testing Instructions:")
    print("1. Open your browser (should be open at index.html)")
    print("2. Select 'Share Encrypted File' mode")
    print("3. Choose test_file.txt")
    print("4. Enter encryption password: 'testpassword123'")
    print("5. Select expiry time: 24 hours")
    print("6. Click 'Share Encrypted File'")
    print("7. Copy the share link and password")
    print("8. Open the share link in a new tab")
    print("9. Enter both passwords:")
    print("   - Sharing password: [copied from step 7]")
    print("   - Encryption password: 'testpassword123'")
    print("10. Click 'Download File'")
    print("11. Verify the downloaded file opens correctly")

    print("\n🔗 Expected Results:")
    print("- ✅ Encryption succeeds without errors")
    print("- ✅ Sharing link and password are displayed")
    print("- ✅ Share page loads and accepts passwords")
    print("- ✅ File downloads successfully")
    print("- ✅ Downloaded file matches original content")

    print("\n🚀 Ready for testing!")
    input("Press Enter when ready to start testing...")

if __name__ == "__main__":
    test_sharing_flow()

