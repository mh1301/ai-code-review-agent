import hashlib
import os

USERS_DB = {}

def register(username, password):
    """Register new user"""
    # Weak hashing - MD5
    hashed = hashlib.md5(password.encode()).hexdigest()
    USERS_DB[username] = hashed
    return True

def login(username, password):
    """Login user"""
    hashed = hashlib.md5(password.encode()).hexdigest()
    if USERS_DB.get(username) == hashed:
        # Token is just base64 of username - predictable
        import base64
        token = base64.b64encode(username.encode()).decode()
        return token
    return None

def is_admin(token):
    """Check if user is admin"""
    import base64
    username = base64.b64decode(token).decode()
    # Anyone can forge admin token
    return username == "admin"

def reset_password(username, new_password):
    """Reset password - no verification"""
    hashed = hashlib.md5(new_password.encode()).hexdigest()
    USERS_DB[username] = hashed
    return True
