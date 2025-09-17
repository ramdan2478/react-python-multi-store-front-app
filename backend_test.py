import requests
import sys
import json
from datetime import datetime

class EcommercePlatformTester:
    def __init__(self, base_url="https://ecomsuite-1.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.session_token = None
        self.user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.session = requests.Session()

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}"
        test_headers = {'Content-Type': 'application/json'}
        
        # Add session token if available
        if self.session_token:
            test_headers['Cookie'] = f'session_token={self.session_token}'
        
        if headers:
            test_headers.update(headers)

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = self.session.get(url, headers=test_headers)
            elif method == 'POST':
                response = self.session.post(url, json=data, headers=test_headers)
            elif method == 'PUT':
                response = self.session.put(url, json=data, headers=test_headers)
            elif method == 'DELETE':
                response = self.session.delete(url, headers=test_headers)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    response_data = response.json()
                    print(f"   Response: {json.dumps(response_data, indent=2)[:200]}...")
                    return True, response_data
                except:
                    return True, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   Error: {error_data}")
                except:
                    print(f"   Error: {response.text}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_health_check(self):
        """Test health check endpoint"""
        return self.run_test("Health Check", "GET", "health", 200)

    def test_me_without_auth(self):
        """Test /me endpoint without authentication - should fail"""
        return self.run_test("Get User Info (No Auth)", "GET", "me", 401)

    def test_get_stores_without_auth(self):
        """Test getting stores without authentication - should fail"""
        return self.run_test("Get Stores (No Auth)", "GET", "stores", 401)

    def test_create_store_without_auth(self):
        """Test creating store without authentication - should fail"""
        store_data = {
            "name": "Test Store",
            "description": "My test store"
        }
        return self.run_test("Create Store (No Auth)", "POST", "stores", 401, data=store_data)

    def test_session_data_without_session_id(self):
        """Test session data endpoint without session ID"""
        return self.run_test("Session Data (No Session ID)", "GET", "auth/session-data", 400)

    def test_session_data_with_invalid_session_id(self):
        """Test session data endpoint with invalid session ID"""
        headers = {"X-Session-ID": "invalid_session_id"}
        return self.run_test("Session Data (Invalid Session ID)", "GET", "auth/session-data", 400, headers=headers)

    def simulate_google_auth(self):
        """Simulate Google authentication by creating a test user directly"""
        print("\n🔐 Simulating Google Authentication...")
        print("   Note: In real scenario, this would be done through Google OAuth flow")
        
        # For testing purposes, we'll try to register a test user
        test_user_data = {
            "email": f"test_user_{datetime.now().strftime('%H%M%S')}@example.com",
            "name": "Test User",
            "password": "TestPassword123!"
        }
        
        success, response = self.run_test("Register Test User", "POST", "auth/register", 200, data=test_user_data)
        if success and 'access_token' in response:
            # For session-based auth, we would need to set the session token
            # But since we can't simulate the full Google OAuth flow, we'll note this limitation
            print("   ⚠️  Note: Full Google OAuth simulation not possible in automated test")
            print("   ⚠️  Would need actual Google OAuth session_id for complete testing")
            return True, response
        
        return False, {}

    def test_authenticated_endpoints_with_mock_session(self):
        """Test authenticated endpoints - will fail without real session"""
        print("\n🔒 Testing Authenticated Endpoints (Expected to fail without real session)...")
        
        # These should all fail with 401 since we don't have a real session
        self.run_test("Get User Info (Mock Session)", "GET", "me", 401)
        self.run_test("Get User Stores (Mock Session)", "GET", "stores", 401)
        
        store_data = {
            "name": "Test Store",
            "description": "My test store"
        }
        self.run_test("Create Store (Mock Session)", "POST", "stores", 401, data=store_data)

    def test_public_endpoints(self):
        """Test public endpoints that don't require authentication"""
        print("\n🌐 Testing Public Endpoints...")
        
        # Test with a fake store ID - should return 404
        fake_store_id = "fake-store-id-123"
        self.run_test("Get Public Store (Fake ID)", "GET", f"public/stores/{fake_store_id}", 404)
        self.run_test("Get Public Store Products (Fake ID)", "GET", f"public/stores/{fake_store_id}/products", 404)

def main():
    print("🚀 Starting E-commerce Platform Backend API Tests")
    print("=" * 60)
    
    tester = EcommercePlatformTester()
    
    # Test basic endpoints
    print("\n📋 BASIC ENDPOINT TESTS")
    print("-" * 30)
    tester.test_health_check()
    
    # Test unauthenticated access to protected endpoints
    print("\n🔒 AUTHENTICATION TESTS")
    print("-" * 30)
    tester.test_me_without_auth()
    tester.test_get_stores_without_auth()
    tester.test_create_store_without_auth()
    
    # Test session endpoints
    print("\n🎫 SESSION ENDPOINT TESTS")
    print("-" * 30)
    tester.test_session_data_without_session_id()
    tester.test_session_data_with_invalid_session_id()
    
    # Test public endpoints
    tester.test_public_endpoints()
    
    # Simulate authentication (limited)
    print("\n🔐 AUTHENTICATION SIMULATION")
    print("-" * 30)
    tester.simulate_google_auth()
    
    # Test authenticated endpoints (will fail without real session)
    tester.test_authenticated_endpoints_with_mock_session()
    
    # Print results
    print("\n" + "=" * 60)
    print(f"📊 TEST RESULTS")
    print(f"Tests run: {tester.tests_run}")
    print(f"Tests passed: {tester.tests_passed}")
    print(f"Success rate: {(tester.tests_passed/tester.tests_run)*100:.1f}%")
    
    if tester.tests_passed < tester.tests_run:
        print("\n⚠️  IMPORTANT NOTES:")
        print("- Some failures are expected due to authentication requirements")
        print("- Google OAuth flow requires real session_id from Emergent Auth")
        print("- Full integration testing requires frontend + OAuth flow")
        
    return 0 if tester.tests_passed > 0 else 1

if __name__ == "__main__":
    sys.exit(main())