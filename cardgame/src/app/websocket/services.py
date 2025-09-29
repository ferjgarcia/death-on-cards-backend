"""Token Services."""

from jose import jwt
from settings import SECRET_KEY, ALGORITHM

class TokenService:

    def decode_access_token(self, token: str):
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload