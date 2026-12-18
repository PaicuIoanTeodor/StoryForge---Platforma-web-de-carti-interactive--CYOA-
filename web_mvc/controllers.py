"""SubscriptionPlansController – controller-ul MVC pentru entitatea SubscriptionPlans (Laboratorul 5).

    Index            GET   /subscriptions/                  lista tuturor planurilor
    Details          GET   /subscriptions/details/<id>/     detaliile unui plan
    Create (GET)     GET   /subscriptions/create/           formularul gol
    Create (POST)    POST  /subscriptions/create/           salvarea planului nou (Save)
    Edit (GET)       GET   /subscriptions/edit/<id>/        formularul completat cu datele planului
    Edit (POST)      POST  /subscriptions/edit/<id>/        salvarea modificărilor (Save)
Datele se citesc prin SubscriptionPlanAccessor, iar adăugarea / modificarea trece prin SubscriptionService (Laborator 11: cache + jurnal).
"""
from functools import wraps

from django.contrib import messages
from django.db import Error as DatabaseError
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from nivel_acces_date.subscription_plan_accessor import SubscriptionPlanAccessor
from servicii.exceptions import NotFoundError
from servicii.interfaces import ISubscriptionService
from web_mvc.viewmodels import SubscriptionPlanViewModel

# decoratorii de verb HTTP sunt scrise pentru funcții; method_decorator îi adaptează pentru metodele clasei
get_only = method_decorator(require_GET)
post_only = method_decorator(require_POST)
get_or_post = method_decorator(require_http_methods(["GET", "POST"]))

TEMPLATES = "web_mvc/subscriptions/"


def handle_db_errors(action):
    """Pentru metodele controller-ului (self, request, ...): dacă baza de date nu răspunde, afișează o pagină de eroare."""
    @wraps(action)
    def wrapper(*args, **kwargs):
        try:
            return action(*args, **kwargs)
        except DatabaseError as exc:
            return render(args[1], "web_mvc/db_error.html", {"error": f"{type(exc).__name__}: {exc}"}, status=503)
    return wrapper


class SubscriptionPlansController:

    def __init__(self, accessor: SubscriptionPlanAccessor, service: ISubscriptionService):
        self.accessor = accessor                       # citiri simple (injectat de container)
        self.service = service                         # scrieri: serviciul invalidează cache-ul planurilor și jurnalizează

    def _get_or_404(self, plan_id):
        plan = self.accessor.get_by_id(plan_id)
        if plan is None:
            raise Http404("Planul nu există")
        return plan

    # ---------------- Exercițiul 1 ----------------
    @get_only
    @handle_db_errors
    def index(self, request):
        """Index: toate planurile."""
        return render(request, TEMPLATES + "index.html", {"plans": self.accessor.get_all(), "nav": "plans"})

    @get_only
    @handle_db_errors
    def details(self, request, plan_id):
        """Details: un plan, după id."""
        return render(request, TEMPLATES + "details.html", {"plan": self._get_or_404(plan_id), "nav": "plans"})

    # ---------------- Exercițiul 2: Create ----------------
    @get_or_post
    def create(self, request):
        """Dispecer: GET afișează formularul, POST îl salvează."""
        return self.create_post(request) if request.method == "POST" else self.create_get(request)

    @get_only
    @handle_db_errors
    def create_get(self, request):
        return render(request, TEMPLATES + "create.html", {"form": SubscriptionPlanViewModel(), "nav": "plans"})

    @post_only
    @handle_db_errors
    def create_post(self, request):
        form = SubscriptionPlanViewModel(request.POST)
        if not form.is_valid():                               # erori de validare: se reafișează formularul
            return render(request, TEMPLATES + "create.html", {"form": form, "nav": "plans"})
        plan = self.service.create_plan(form.cleaned_data)
        messages.success(request, f"Planul „{plan.name}” a fost creat.")
        return redirect("subscriptions_details", plan_id=plan.id)

    # ---------------- Exercițiul 2: Edit ----------------
    @get_or_post
    def edit(self, request, plan_id):
        return self.edit_post(request, plan_id) if request.method == "POST" else self.edit_get(request, plan_id)

    @get_only
    @handle_db_errors
    def edit_get(self, request, plan_id):
        plan = self._get_or_404(plan_id)
        return render(request, TEMPLATES + "edit.html",
                      {"form": SubscriptionPlanViewModel.from_entity(plan), "plan": plan, "nav": "plans"})

    @post_only
    @handle_db_errors
    def edit_post(self, request, plan_id):
        plan = self._get_or_404(plan_id)
        form = SubscriptionPlanViewModel(request.POST)
        if not form.is_valid():
            return render(request, TEMPLATES + "edit.html", {"form": form, "plan": plan, "nav": "plans"})
        try:
            updated = self.service.update_plan(plan.id, form.cleaned_data)
        except NotFoundError:                                 # șters între timp
            raise Http404("Planul nu mai există")
        messages.success(request, f"Modificările la planul „{updated.name}” au fost salvate.")
        return redirect("subscriptions_details", plan_id=updated.id)
