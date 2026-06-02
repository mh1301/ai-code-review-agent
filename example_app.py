import os
import sqlite3

def get_user(username):
    """Get user from database - INTENTIONALLY BUGGY"""
    conn = sqlite3.connect("users.db")
    # SQL Injection vulnerability
    query = f"SELECT * FROM users WHERE username = '{username}'"
    result = conn.execute(query).fetchone()
    return result

def read_file(filename):
    """Read file - path traversal vulnerability"""
    path = "/data/" + filename
    with open(path) as f:
        return f.read()

def process_payment(amount, card_number):
    """Process payment - logs sensitive data"""
    print(f"Processing payment: {card_number} for ${amount}")
    # No input validation
    total = amount * 1.1
    return total

def fetch_data(url):
    """Fetch data - no timeout, no error handling"""
    import requests
    response = requests.get(url)
    data = eval(response.text)  # eval is dangerous
    return data

API_KEY = "sk-1234567890abcdef"  # Hardcoded secret

def infinite_loop(items):
    """Performance issue - O(n^2)"""
    result = []
    for i in items:
        for j in items:
            if i == j:
                result.append(i)
    return result
