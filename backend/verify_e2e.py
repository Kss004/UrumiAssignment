import requests
import time
import sys

BASE_URL = "http://localhost:8000"

def test_flow():
    print("1. Creating Store...")
    resp = requests.post(f"{BASE_URL}/stores", json={"name": "e2e-test", "type": "medusa"})
    if resp.status_code != 200:
        print(f"Failed to create store: {resp.text}")
        sys.exit(1)
    
    store = resp.json()
    store_id = store['id']
    print(f"   Store created: {store['name']} (ID: {store_id})")
    
    print("2. Waiting for Ready status...")
    for _ in range(60): # Wait up to 60s (Mock mode should be fast)
        resp = requests.get(f"{BASE_URL}/stores")
        stores = resp.json()
        target = next((s for s in stores if s['id'] == store_id), None)
        
        if target and target['status'] == 'Ready':
            print(f"   Store is READY! URL: {target['url']}")
            break
        elif target and target['status'] == 'Failed':
             print(f"   Store FAILED: {target.get('error_message')}")
             sys.exit(1)
        
        print(f"   Current status: {target['status'] if target else 'Unknown'}")
        time.sleep(1)
    else:
        print("   Timeout waiting for Ready status.")
        sys.exit(1)

    print("3. Deleting Store...")
    resp = requests.delete(f"{BASE_URL}/stores/{store_id}")
    if resp.status_code != 200:
        print(f"Failed to delete: {resp.text}")
    else:
        print("   Deletion started.")

    print("E2E Flow Passed!")

if __name__ == "__main__":
    test_flow()
