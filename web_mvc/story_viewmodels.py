"""ViewModel-urile poveștii (Laboratorul 6 – MVC complex).

Povestea (stories) are o cheie străină către utilizatori (author_id), deci ecranele afișează câmpuri din două tabele:
  - StoryRowViewModel    pentru Index: numele autorului (users) + titlu, limbă, stare, cost, rating (stories)
                         (echivalentul clasei CarViewModel: CompanyName + ManufactureDate, Model, Price, Sold)
  - StoryCreateViewModel pentru Create: lista de selecție cu autorii (cheia străină) + câmpurile poveștii
"""
from dataclasses import dataclass
from decimal import Decimal

from django import forms
from django.utils.text import slugify

from librarie_modele.models import Stories
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.user_accessor import UserAccessor
from web_mvc.viewmodels import CHECK, CONTROL, MESSAGES_RO, SELECT

STORY_FIELD = Stories._meta.get_field


@dataclass
class StoryRowViewModel:
    """Un rând din Index: date din Stories + numele autorului din tabelul Users."""
    id: int
    author_name: str
    title: str
    language: str
    status: str
    default_chapter_cost: int
    rating_avg: Decimal
    created_at: object

    @classmethod
    def from_entity(cls, story):
        return cls(story.id, str(story.author), story.title, story.language, story.get_status_display(),
                   story.default_chapter_cost, story.rating_avg, story.created_at)


class AuthorChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, user):
        return f"{user.display_name or user.username} ({user.username})"


class StoryCreateViewModel(forms.Form):
    author = AuthorChoiceField(queryset=UserAccessor().get_all(), error_messages=MESSAGES_RO, label="Autor",
                               empty_label="– alege autorul –", widget=forms.Select(attrs=SELECT))
    title = forms.CharField(error_messages=MESSAGES_RO, label="Titlu", max_length=200, widget=forms.TextInput(attrs=CONTROL))
    slug = forms.CharField(error_messages=MESSAGES_RO, label="Slug (adresa poveștii)", max_length=220, required=False,
                           widget=forms.TextInput(attrs=CONTROL), help_text="Se completează automat din titlu dacă rămâne gol.")
    synopsis = forms.CharField(error_messages=MESSAGES_RO, label="Sinopsis", required=False,
                               widget=forms.Textarea(attrs={**CONTROL, "rows": 3}))
    language = forms.ChoiceField(error_messages=MESSAGES_RO, label="Limba", initial="ro", widget=forms.Select(attrs=SELECT),
                                 choices=[("ro", "română"), ("en", "engleză")])
    maturity_rating = forms.ChoiceField(error_messages=MESSAGES_RO, label="Public țintă", initial="all",
                                        choices=STORY_FIELD("maturity_rating").choices, widget=forms.Select(attrs=SELECT))
    status = forms.ChoiceField(error_messages=MESSAGES_RO, label="Stare", initial="draft",
                               choices=STORY_FIELD("status").choices, widget=forms.Select(attrs=SELECT))
    default_chapter_cost = forms.IntegerField(error_messages=MESSAGES_RO, label="Cost implicit per capitol (tokenuri)",
                                              min_value=0, max_value=100, initial=1, widget=forms.NumberInput(attrs=CONTROL))

    def __init__(self, *args, story_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.story_id = story_id                                           # la Edit, povestea editată (exclusă din verificarea slug-ului)
        self.fields["author"].queryset = UserAccessor().get_all()          # lista autorilor, reîncărcată la fiecare cerere

    def clean(self):
        data = super().clean()
        title = data.get("title")
        if title:
            slug = slugify(data.get("slug") or title)           # slug gol -> se generează din titlu
            data["slug"] = slug
            if not slug:
                self.add_error("slug", "Slug invalid.")
            elif StoryAccessor().slug_exists(slug, exclude_id=self.story_id):
                self.add_error("slug", f"Slug-ul „{slug}” este deja folosit de altă poveste.")
        return data

    @classmethod
    def from_entity(cls, story):
        """ViewModel inițializat cu datele unei povești existente (pentru Edit, acțiunea GET)."""
        return cls(story_id=story.id, initial={
            "author": story.author_id, "title": story.title, "slug": story.slug, "synopsis": story.synopsis,
            "language": story.language, "maturity_rating": story.maturity_rating, "status": story.status,
            "default_chapter_cost": story.default_chapter_cost})


class MyStoryViewModel(StoryCreateViewModel):
    """Aceleași reguli ca la administrator, dar fără alegerea autorului: autorul este utilizatorul din rută."""
    author = None

    def __init__(self, *args, story_id=None, **kwargs):
        forms.Form.__init__(self, *args, **kwargs)
        self.story_id = story_id


class ChapterViewModel(forms.Form):
    number = forms.IntegerField(error_messages=MESSAGES_RO, label="Număr capitol", min_value=1, max_value=999,
                                widget=forms.NumberInput(attrs=CONTROL))
    title = forms.CharField(error_messages=MESSAGES_RO, label="Titlu", max_length=200, widget=forms.TextInput(attrs=CONTROL))
    content = forms.CharField(error_messages=MESSAGES_RO, label="Text", widget=forms.Textarea(attrs={**CONTROL, "rows": 8}))
    token_cost = forms.IntegerField(error_messages=MESSAGES_RO, label="Cost în tokenuri", min_value=0, max_value=100, required=False,
                                    widget=forms.NumberInput(attrs=CONTROL), help_text="Gol = costul implicit al poveștii.")
    choices_text = forms.CharField(error_messages=MESSAGES_RO, label="Alegeri", required=False,
                                   widget=forms.Textarea(attrs={**CONTROL, "rows": 4}),
                                   help_text="Câte o alegere pe linie: text => numărul capitolului următor. Fără „=> număr” (sau „=> final”) = final.")

    def __init__(self, *args, story_id=None, chapter_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.story_id, self.chapter_id = story_id, chapter_id

    def clean_number(self):
        from nivel_acces_date.chapter_accessor import ChapterAccessor
        number = self.cleaned_data["number"]
        if ChapterAccessor().number_exists(self.story_id, number, exclude_id=self.chapter_id):
            raise forms.ValidationError(f"Capitolul {number} există deja în această poveste.")
        return number

    def clean_choices_text(self):
        from servicii.exceptions import BusinessValidationError
        from servicii.story_service import parse_choices
        try:
            self.choices = parse_choices(self.cleaned_data.get("choices_text"))
        except BusinessValidationError as exc:
            raise forms.ValidationError(exc.message)
        return self.cleaned_data.get("choices_text")

    @staticmethod
    def payload_from_json(payload):
        """În JSON alegerile vin ca listă: [{"text": "...", "next": 2}]; formularul le așteaptă ca text (câte o alegere pe linie)."""
        payload = dict(payload)
        if isinstance(payload.get("choices"), list):
            payload["choices_text"] = "\n".join(f"{c.get('text', '')} => {c.get('next') or 'final'}" for c in payload["choices"])
        return payload

    @property
    def data_for_service(self):
        data = dict(self.cleaned_data)
        data["choices"] = self.choices
        return data

    @classmethod
    def from_entity(cls, chapter, choices):
        text = "\n".join(f"{c.text} => {c.next_number}" if c.next_number else f"{c.text} => final" for c in choices)
        return cls(story_id=chapter.story_id, chapter_id=chapter.id, initial={
            "number": chapter.number, "title": chapter.title, "content": chapter.content,
            "token_cost": chapter.token_cost, "choices_text": text})


class ReasonViewModel(forms.Form):
    """Motivul scris de administrator la blocarea unui utilizator sau a unei povești."""
    reason = forms.CharField(error_messages=MESSAGES_RO, label="Motiv", min_length=5, max_length=500,
                             widget=forms.Textarea(attrs={**CONTROL, "rows": 2, "placeholder": "Motivul (obligatoriu, minim 5 caractere)"}))


class UserViewModel(forms.Form):
    """Formularul administratorului pentru crearea și editarea unui utilizator."""
    username = forms.CharField(error_messages=MESSAGES_RO, label="Utilizator", max_length=50, widget=forms.TextInput(attrs=CONTROL),
                               help_text="Litere, cifre, „.”, „-” sau „_”.")
    email = forms.EmailField(error_messages={**MESSAGES_RO, "invalid": "Adresă de email invalidă."}, label="Email", max_length=254,
                             widget=forms.EmailInput(attrs=CONTROL))
    display_name = forms.CharField(error_messages=MESSAGES_RO, label="Nume afișat", max_length=100, required=False,
                                   widget=forms.TextInput(attrs=CONTROL))
    password = forms.CharField(error_messages=MESSAGES_RO, label="Parolă", min_length=6, max_length=128, required=False,
                               widget=forms.PasswordInput(attrs=CONTROL, render_value=False),
                               help_text="Obligatorie la creare; la editare, gol = parola rămâne neschimbată.")

    def __init__(self, *args, user_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_id = user_id
        if user_id is None:
            self.fields["password"].required = True

    def clean_username(self):
        import re
        username = self.cleaned_data["username"].strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]+", username):
            raise forms.ValidationError("Folosește doar litere, cifre, „.”, „-” sau „_”.")
        if UserAccessor().username_exists(username, exclude_id=self.user_id):
            raise forms.ValidationError(f"Utilizatorul „{username}” există deja.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if UserAccessor().email_exists(email, exclude_id=self.user_id):
            raise forms.ValidationError("Există deja un cont cu acest email.")
        return email

    @classmethod
    def from_entity(cls, user):
        return cls(user_id=user.id, initial={"username": user.username, "email": user.email, "display_name": user.display_name})
