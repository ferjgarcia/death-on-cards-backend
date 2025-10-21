"""Token Services."""

from jose import jwt
from settings import SECRET_KEY, ALGORITHM


class TokenService:
    """
    Service class for handling token operations.
    """

    def decode_access_token(self, token: str):
        """
        Decode token and return the payload.
        """
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
