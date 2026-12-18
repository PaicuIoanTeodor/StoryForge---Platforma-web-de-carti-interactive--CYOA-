"""AuthService – autentificarea: login cu parolă și token de acces semnat (expiră după TOKEN_SECONDS).

Tokenul este un șir semnat cu SECRET_KEY care conține id-ul utilizatorului; se trimite în antetul  Authorization: Bearer <token>.
Serverul nu păstrează nimic: verifică semnătura și vechimea la fiecare cerere, apoi citește utilizatorul din baza de date,
deci un cont șters sau schimbat de administrator este văzut imediat (un cont blocat se poate autentifica, dar nu poate face acțiuni).
"""

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core import signing

from servicii.exceptions import UnauthorizedError
from nivel_acces_date.user_accessor import UserAccessor
from servicii.interfaces import IAuthService
from servicii.log import get_logger, logged

logger = get_logger("AuthService")
SALT = "storyforge.access-token"


@logged
class AuthService(IAuthService):

    def __init__(self, users: UserAccessor):
        self.users = users                 # nivelul de acces la date pentru utilizatori

    def login(self, username, password):
        user = self.users.get_by_username(username)
        if user is None or user.status == "deleted" or not check_password(password or "", user.password_hash):
            logger.warning("Autentificare eșuată pentru „%s”", username)
            raise UnauthorizedError("Utilizator sau parolă greșite.")
        logger.info("Autentificare reușită: %s (%s)", user.username, user.role)
        return user, self.issue_token(user)

    def issue_token(self, user):
        return signing.dumps({"uid": user.id}, salt=SALT)

    def authenticate(self, token):
        """Utilizatorul din token sau UnauthorizedError (token lipsă, modificat, expirat sau cont șters)."""
        try:
            uid = signing.loads(token, salt=SALT, max_age=settings.TOKEN_SECONDS)["uid"]
        except signing.SignatureExpired:
            raise UnauthorizedError("Tokenul a expirat; autentifică-te din nou.")
        except (signing.BadSignature, KeyError, TypeError):
            raise UnauthorizedError("Token invalid.")
        user = self.users.get_by_id(uid)
        if user is None or user.status == "deleted":
            raise UnauthorizedError("Contul nu mai există.")
        return user

    def demo_accounts(self):
        """Conturile din demonstrație, pentru comutatorul „autentifică-te ca…” (doar când DEMO_MODE este activ)."""
        return [u for u in self.users.get_all()]

    def login_as(self, user_id):
        """Autentificare fără parolă, folosită DOAR de comutatorul de demonstrație (DEMO_MODE)."""
        user = self.users.get_by_id(user_id)
        if user is None or user.status == "deleted":
            raise UnauthorizedError("Contul nu există.")
        logger.info("Comutator demo: autentificat ca %s (%s)", user.username, user.role)
        return user, self.issue_token(user)
