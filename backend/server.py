from fastapi import FastAPI, APIRouter, Depends, HTTPException, status, Cookie, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, validator
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from pathlib import Path
import os
import uuid
import jwt
import hashlib
import bcrypt
import logging
import requests
from enum import Enum

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Configuration
SECRET_KEY = os.environ.get('SECRET_KEY', 'your-secret-key-here')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Create FastAPI app
app = FastAPI(title="Multi-Store E-commerce Platform", version="1.0.0")
api_router = APIRouter(prefix="/api")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Enums
class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    STORE_OWNER = "store_owner"
    MANAGER = "manager"
    FULFILLMENT_ADMIN = "fulfillment_admin"
    CUSTOMER = "customer"

class ProductType(str, Enum):
    PHYSICAL = "physical"
    DIGITAL = "digital"

class OrderStatus(str, Enum):
    PENDING = "pending"
    PENDING_PAYMENT = "pending_payment"
    PAID = "paid"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"

class PaymentMethod(str, Enum):
    CREDIT_CARD = "credit_card"
    BANK_TRANSFER = "bank_transfer"
    GOPAY = "gopay"
    SHOPEEPAY = "shopeepay"
    QRIS = "qris"
    COD = "cod"

# Pydantic Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    name: str
    picture: Optional[str] = None
    password_hash: Optional[str] = None
    is_google_user: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    email: EmailStr
    name: str
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Store(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    logo_url: Optional[str] = None
    owner_id: str
    settings: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StoreCreate(BaseModel):
    name: str
    description: Optional[str] = None
    logo_url: Optional[str] = None

class StoreMember(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    store_id: str
    user_id: str
    role: UserRole
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    store_id: str
    name: str
    description: Optional[str] = None
    price: int  # Price in cents/smallest currency unit
    type: ProductType
    inventory_quantity: Optional[int] = None  # For physical products
    weight: Optional[float] = None  # For shipping calculations
    dimensions: Optional[Dict[str, float]] = None  # {"length": 10, "width": 5, "height": 2}
    download_url: Optional[str] = None  # For digital products
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ProductCreate(BaseModel):
    name: str
    description: Optional[str] = None
    price: int
    type: ProductType
    inventory_quantity: Optional[int] = None
    weight: Optional[float] = None
    dimensions: Optional[Dict[str, float]] = None
    download_url: Optional[str] = None

class Order(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    store_id: str
    customer_id: str
    items: List[Dict[str, Any]]  # [{"product_id": "...", "quantity": 2, "price": 100}]
    total_amount: int
    payment_method: PaymentMethod
    payment_status: str = "pending"
    order_status: OrderStatus = OrderStatus.PENDING
    shipping_address: Optional[Dict[str, str]] = None
    fulfillment_type: str = "shipping"  # "shipping" or "pickup"
    payment_data: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderCreate(BaseModel):
    store_id: str
    items: List[Dict[str, Any]]
    payment_method: PaymentMethod
    shipping_address: Optional[Dict[str, str]] = None
    fulfillment_type: str = "shipping"

# Authentication helpers
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

# Authentication dependency
async def get_current_user(
    request: Request,
    session_token: Optional[str] = Cookie(None),
    authorization: Optional[str] = None
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    token = None
    
    # Check session token from cookie first
    if session_token:
        # Verify session token in database
        session = await db.sessions.find_one({"session_token": session_token})
        if session and session.get('expires_at'):
            # Handle both timezone-aware and naive datetimes
            expires_at = session.get('expires_at')
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            
            if expires_at > datetime.now(timezone.utc):
                user = await db.users.find_one({"id": session['user_id']})
                if user:
                    return User(**user)
    
    # Fallback to Authorization header
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
    
    if not token:
        raise credentials_exception
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    
    user = await db.users.find_one({"id": user_id})
    if user is None:
        raise credentials_exception
    
    return User(**user)

# Check if user has access to store
async def check_store_access(user: User, store_id: str, required_roles: List[UserRole] = None):
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    
    # Super admin has access to all stores
    if await is_super_admin(user.id):
        return True
    
    # Check store membership
    membership = await db.store_members.find_one({
        "user_id": user.id,
        "store_id": store_id
    })
    
    if not membership:
        raise HTTPException(status_code=403, detail="No access to this store")
    
    if required_roles and membership['role'] not in required_roles:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    
    return True

async def is_super_admin(user_id: str) -> bool:
    # Check if user is super admin (you can implement this based on your requirements)
    admin = await db.super_admins.find_one({"user_id": user_id})
    return admin is not None

# Auth Routes
@api_router.post("/auth/register")
async def register(user_data: UserCreate):
    # Check if user already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create new user
    user = User(
        email=user_data.email,
        name=user_data.name,
        password_hash=hash_password(user_data.password),
        is_google_user=False
    )
    
    user_dict = user.dict()
    await db.users.insert_one(user_dict)
    
    # Create access token
    access_token = create_access_token(data={"sub": user.id})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name
        }
    }

@api_router.post("/auth/login")
async def login(user_data: UserLogin):
    # Find user
    user_doc = await db.users.find_one({"email": user_data.email})
    if not user_doc:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    user = User(**user_doc)
    
    # Verify password
    if not user.password_hash or not verify_password(user_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    # Create access token
    access_token = create_access_token(data={"sub": user.id})
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name
        }
    }

@api_router.get("/auth/session-data")
async def get_session_data(request: Request):
    session_id = request.headers.get("X-Session-ID")
    if not session_id:
        raise HTTPException(status_code=400, detail="Session ID required")
    
    # Call Emergent Auth API
    try:
        response = requests.get(
            "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
            headers={"X-Session-ID": session_id}
        )
        
        if response.status_code != 200:
            raise HTTPException(status_code=400, detail="Invalid session ID")
        
        user_data = response.json()
        
        # Check if user exists
        existing_user = await db.users.find_one({"email": user_data["email"]})
        
        if existing_user:
            user = User(**existing_user)
        else:
            # Create new user
            user = User(
                email=user_data["email"],
                name=user_data["name"],
                picture=user_data.get("picture"),
                is_google_user=True
            )
            user_dict = user.dict()
            await db.users.insert_one(user_dict)
        
        # Store session token
        session_token = user_data["session_token"]
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)
        
        await db.sessions.insert_one({
            "user_id": user.id,
            "session_token": session_token,
            "expires_at": expires_at,
            "created_at": datetime.now(timezone.utc)
        })
        
        return {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "picture": user.picture,
            "session_token": session_token
        }
        
    except requests.RequestException:
        raise HTTPException(status_code=500, detail="Authentication service unavailable")

@api_router.post("/auth/logout")
async def logout(
    request: Request,
    session_token: Optional[str] = Cookie(None),
    user: User = Depends(get_current_user)
):
    if session_token:
        await db.sessions.delete_one({"session_token": session_token})
    
    return {"message": "Logged out successfully"}

# Store Routes
@api_router.post("/stores", response_model=Store)
async def create_store(
    store_data: StoreCreate,
    user: User = Depends(get_current_user)
):
    # Create store
    store = Store(
        name=store_data.name,
        description=store_data.description,
        logo_url=store_data.logo_url,
        owner_id=user.id
    )
    
    store_dict = store.dict()
    await db.stores.insert_one(store_dict)
    
    # Add user as store owner
    store_member = StoreMember(
        store_id=store.id,
        user_id=user.id,
        role=UserRole.STORE_OWNER
    )
    
    await db.store_members.insert_one(store_member.dict())
    
    return store

@api_router.get("/stores", response_model=List[Store])
async def get_user_stores(user: User = Depends(get_current_user)):
    # Get stores where user is a member
    memberships = await db.store_members.find({"user_id": user.id}).to_list(100)
    store_ids = [m["store_id"] for m in memberships]
    
    if not store_ids:
        return []
    
    stores = await db.stores.find({"id": {"$in": store_ids}}).to_list(100)
    return [Store(**store) for store in stores]

@api_router.get("/stores/{store_id}", response_model=Store)
async def get_store(
    store_id: str,
    user: User = Depends(get_current_user)
):
    await check_store_access(user, store_id)
    
    store = await db.stores.find_one({"id": store_id})
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    
    return Store(**store)

# Product Routes
@api_router.post("/stores/{store_id}/products", response_model=Product)
async def create_product(
    store_id: str,
    product_data: ProductCreate,
    user: User = Depends(get_current_user)
):
    await check_store_access(user, store_id, [UserRole.STORE_OWNER, UserRole.MANAGER])
    
    product = Product(
        store_id=store_id,
        name=product_data.name,
        description=product_data.description,
        price=product_data.price,
        type=product_data.type,
        inventory_quantity=product_data.inventory_quantity,
        weight=product_data.weight,
        dimensions=product_data.dimensions,
        download_url=product_data.download_url
    )
    
    product_dict = product.dict()
    await db.products.insert_one(product_dict)
    
    return product

@api_router.get("/stores/{store_id}/products", response_model=List[Product])
async def get_store_products(
    store_id: str,
    user: User = Depends(get_current_user)
):
    await check_store_access(user, store_id)
    
    products = await db.products.find({"store_id": store_id, "is_active": True}).to_list(100)
    return [Product(**product) for product in products]

# Public store routes (for customers)
@api_router.get("/public/stores/{store_id}")
async def get_public_store(store_id: str):
    store = await db.stores.find_one({"id": store_id, "is_active": True})
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    
    return {
        "id": store["id"],
        "name": store["name"],
        "description": store["description"],
        "logo_url": store["logo_url"]
    }

@api_router.get("/public/stores/{store_id}/products")
async def get_public_store_products(store_id: str):
    # Verify store exists and is active
    store = await db.stores.find_one({"id": store_id, "is_active": True})
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    
    products = await db.products.find({"store_id": store_id, "is_active": True}).to_list(100)
    return [
        {
            "id": product["id"],
            "name": product["name"],
            "description": product["description"],
            "price": product["price"],
            "type": product["type"],
            "inventory_quantity": product.get("inventory_quantity")
        }
        for product in products
    ]

# Health check
@api_router.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc)}

@api_router.get("/me")
async def get_current_user_info(user: User = Depends(get_current_user)):
    """Get current user information"""
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "picture": user.picture,
        "is_google_user": user.is_google_user
    }

# Include router
app.include_router(api_router)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()