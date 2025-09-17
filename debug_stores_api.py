import requests
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import os
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
ROOT_DIR = Path(__file__).parent / 'backend'
load_dotenv(ROOT_DIR / '.env')

async def debug_stores_issue():
    print("🔍 Debugging stores API issue...")
    
    # Connect to MongoDB
    mongo_url = os.environ['MONGO_URL']
    client = AsyncIOMotorClient(mongo_url)
    db = client[os.environ['DB_NAME']]
    
    try:
        # Check what's in the users collection
        users = await db.users.find({}).to_list(10)
        print(f"Users in database: {len(users)}")
        for user in users:
            print(f"  User: {user.get('email', 'No email')} - ID: {user.get('id', 'No ID')}")
        
        # Check sessions
        sessions = await db.sessions.find({}).to_list(10)
        print(f"Sessions in database: {len(sessions)}")
        for session in sessions:
            print(f"  Session: {session.get('user_id', 'No user_id')} - Token: {session.get('session_token', 'No token')[:20]}...")
        
        # Check stores
        stores = await db.stores.find({}).to_list(10)
        print(f"Stores in database: {len(stores)}")
        
        # Check store_members
        store_members = await db.store_members.find({}).to_list(10)
        print(f"Store members in database: {len(store_members)}")
        
        # Test API call with a valid session token if available
        if sessions:
            session_token = sessions[0]['session_token']
            print(f"\n🔍 Testing API call with session token...")
            
            headers = {
                'Cookie': f'session_token={session_token}',
                'Content-Type': 'application/json'
            }
            
            try:
                response = requests.get(
                    "https://ecomsuite-1.preview.emergentagent.com/api/stores",
                    headers=headers,
                    timeout=10
                )
                print(f"API Response Status: {response.status_code}")
                if response.status_code != 200:
                    print(f"API Response Text: {response.text}")
                else:
                    print(f"API Response: {response.json()}")
            except Exception as e:
                print(f"API call failed: {e}")
        
    except Exception as e:
        print(f"Error during debugging: {e}")
    finally:
        client.close()

if __name__ == "__main__":
    asyncio.run(debug_stores_issue())