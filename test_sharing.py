#!/usr/bin/env python3
"""
Test script for the file sharing functionality.
"""

import requests
import time

def test_sharing_workflow():
    base_url = "http://localhost:5000"

    print("🧪 Testing File Sharing System")
    print("=" * 50)

    # Test 1: Health check
    print("1. Testing API health...")
    response = requests.get(f"{base_url}/api/health")
    if response.status_code == 200:
        print("✅ API is healthy")
    else:
        print("❌ API health check failed")
        return False

    # Test 2: Encrypt and share file
    print("\n2. Testing file encryption and sharing...")
    with open('test_file.txt', 'rb') as f:
        files = {'file': ('test_file.txt', f, 'text/plain')}
        data = {'password': 'testpassword123', 'expiry_hours': '24'}

        response = requests.post(f"{base_url}/api/encrypt", files=files, data=data)

        if response.status_code == 200:
            result = response.json()
            share_link = result['share_link']
            share_password = result['share_password']
            print("✅ File encrypted successfully")
            print(f"   Share link: {share_link}")
            print(f"   Share password: {share_password}")
        else:
            print("❌ File encryption failed")
            print(f"   Error: {response.text}")
            return False

    # Test 3: Access sharing page
    print("\n3. Testing share link access...")
    share_id = share_link.split('/')[-1]
    response = requests.get(f"{base_url}/share/{share_id}")

    if response.status_code == 200 and "Secure File Download" in response.text:
        print("✅ Share page accessible")
    else:
        print("❌ Share page not accessible")
        return False

    # Test 4: Attempt download with wrong password
    print("\n4. Testing wrong password rejection...")
    data = {'share_password': 'wrongpassword'}
    response = requests.post(f"{base_url}/share/{share_id}", data=data)

    if response.status_code == 200 and "Incorrect password" in response.text:
        print("✅ Wrong password correctly rejected")
    else:
        print("❌ Wrong password not rejected properly")
        return False

    # Test 5: Download with correct credentials
    print("\n5. Testing correct password download...")
    download_url = f"{base_url}/download/{share_id}/{share_password}?encryption_password=testpassword123"
    response = requests.get(download_url)

    if response.status_code == 200:
        # Save downloaded file
        with open('downloaded_test_file.txt', 'wb') as f:
            f.write(response.content)

        # Verify content
        with open('downloaded_test_file.txt', 'r') as f:
            downloaded_content = f.read()

        with open('test_file.txt', 'r') as f:
            original_content = f.read()

        if downloaded_content == original_content:
            print("✅ File downloaded and decrypted correctly")
            print("   Content matches original!")
        else:
            print("❌ Downloaded content doesn't match original")
            return False
    else:
        print("❌ Download failed")
        print(f"   Error: {response.text}")
        return False

    print("\n🎉 All tests passed! File sharing system is working correctly.")
    print("\nTest files created:")
    print("- test_file.txt (original)")
    print("- downloaded_test_file.txt (decrypted download)")

    return True

if __name__ == "__main__":
    test_sharing_workflow()

