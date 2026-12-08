from django.contrib.auth.hashers import PBKDF2PasswordHasher


class FastPBKDF2PasswordHasher(PBKDF2PasswordHasher):
    """Development-only: fewer iterations so seeding 500+ staff logins is quick.
    Remove from PASSWORD_HASHERS in settings.py before real production use."""
    iterations = 30000
