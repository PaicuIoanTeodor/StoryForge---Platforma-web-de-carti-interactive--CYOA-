"""WalletAccessor – portofelul de tokenuri, tranzacțiile și capitolele deblocate."""
from librarie_modele.models import ChapterUnlocks, TokenTransactions, TokenWallets


class WalletAccessor:

    def get_balance(self, user_id):
        wallet = TokenWallets.objects.filter(user_id=user_id).first()
        return wallet.balance if wallet else 0

    def lock(self, user_id):
        """Portofelul utilizatorului, blocat pentru modificare (se apelează în interiorul unei tranzacții)."""
        TokenWallets.objects.get_or_create(user_id=user_id)
        return TokenWallets.objects.select_for_update().get(user_id=user_id)

    def change(self, user_id, amount, kind, description):
        """Adaugă (amount > 0) sau scade (amount < 0) tokenuri și înregistrează tranzacția."""
        wallet = self.lock(user_id)
        wallet.balance += amount
        wallet.save(update_fields=["balance"])
        TokenTransactions.objects.create(user_id=user_id, amount=amount, kind=kind, description=description)
        return wallet.balance

    def get_transactions(self, user_id, limit=50):
        return list(TokenTransactions.objects.filter(user_id=user_id)[:limit])

    def is_unlocked(self, user_id, chapter_id):
        return ChapterUnlocks.objects.filter(user_id=user_id, chapter_id=chapter_id).exists()

    def unlocked_ids(self, user_id, story_id):
        return set(ChapterUnlocks.objects.filter(user_id=user_id, chapter__story_id=story_id).values_list("chapter_id", flat=True))

    def unlock(self, user_id, chapter_id, spent=0):
        return ChapterUnlocks.objects.get_or_create(user_id=user_id, chapter_id=chapter_id, defaults={"tokens_spent": spent})[1]
