"""TokenPackAccessor – pachetele de tokenuri care se pot cumpăra fără abonament."""
from librarie_modele.models import TokenPacks


class TokenPackAccessor:

    def get_active(self):
        return list(TokenPacks.objects.filter(is_active=True))

    def get_by_id(self, pack_id):
        return TokenPacks.objects.filter(pk=pack_id).first()
