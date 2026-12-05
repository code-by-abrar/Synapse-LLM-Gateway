# Authentication and Security Utilities
# This file will be populated with API Key hashing and validation utilities during Phase 3.

import hashlib

def hash_api_key(key: str) -> str:
    """
    Hash the API key using SHA-256 for secure storage and lookup.
    """
    return hashlib.sha256(key.encode()).hexdigest()
