"""StoriesController – controller-ul MVC pentru povești (Laboratorul 6 – MVC complex).

    Index           GET   /stories/          lista poveștilor, cu numele autorului (câmp din alt tabel)
    Create (GET)    GET   /stories/create/   formularul gol (cu lista de selecție a autorilor – cheia străină)
    Create (POST)   POST  /stories/create/   salvarea poveștii noi
"""
from django.contrib import messages
from django.db import Error as DatabaseError
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from nivel_acces_date.story_accessor import StoryAccessor
from servicii.interfaces import IStoryService
from web_mvc.controllers import handle_db_errors
from web_mvc.story_viewmodels import StoryCreateViewModel, StoryRowViewModel

get_only = method_decorator(require_GET)
post_only = method_decorator(require_POST)
get_or_post = method_decorator(require_http_methods(["GET", "POST"]))

TEMPLATES = "web_mvc/stories/"


class StoriesController:

    def __init__(self, accessor: StoryAccessor, service: IStoryService):
        self.accessor = accessor                       # citiri (injectat de container)
        self.service = service                         # scrieri: serviciul invalidează cache-ul catalogului și jurnalizează

    @get_only
    @handle_db_errors
    def index(self, request):
        """Index: fiecare poveste este transformată într-un StoryRowViewModel (poveste + numele autorului)."""
        rows = [StoryRowViewModel.from_entity(story) for story in self.accessor.get_all()]
        return render(request, TEMPLATES + "index.html", {"rows": rows, "nav": "stories"})

    @get_or_post
    def create(self, request):
        """Dispecer: GET afișează formularul, POST îl salvează."""
        return self.create_post(request) if request.method == "POST" else self.create_get(request)

    @get_only
    @handle_db_errors
    def create_get(self, request):
        return render(request, TEMPLATES + "create.html", {"form": StoryCreateViewModel(), "nav": "stories"})

    @post_only
    @handle_db_errors
    def create_post(self, request):
        form = StoryCreateViewModel(request.POST)
        if not form.is_valid():
            return render(request, TEMPLATES + "create.html", {"form": form, "nav": "stories"})
        story = self.service.create(form.cleaned_data)
        messages.success(request, f"Povestea „{story.title}” a fost creată (autor: {story.author}).")
        return redirect("stories_index")
