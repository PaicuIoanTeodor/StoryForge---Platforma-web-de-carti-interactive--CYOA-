"""AdminUsersController: utilizatori – listă, detalii, CRUD, ban cu motiv obligatoriu, ștergere logică și restaurare."""
from django.contrib import messages
from django.shortcuts import redirect, render

from servicii.interfaces import IUserService
from web_mvc.admin_area.common import TEMPLATES, get_only, get_or_post, post_only, service_errors, user_page
from web_mvc.controllers import handle_db_errors
from web_mvc.story_viewmodels import ReasonViewModel, UserViewModel


class AdminUsersController:

    def __init__(self, users: IUserService):
        self.users = users

    @get_only
    @handle_db_errors
    def users_list(self, request):
        show_deleted = request.GET.get("sterse") == "1"
        return render(request, TEMPLATES + "users.html", {"users": self.users.list_users(include_deleted=show_deleted),
                                                          "show_deleted": show_deleted, "nav": "users"})

    @get_only
    @handle_db_errors
    def user_details(self, request, user_id):
        user, balance, sub = self.users.profile(user_id, include_deleted=True)
        return render(request, TEMPLATES + "user_details.html", {
            "u": user, "balance": balance, "sub": sub, **{k: v for k, v in self.users.recent_activity(user_id, 10).items()},
            "form": ReasonViewModel(), "nav": "users"})

    @post_only
    @service_errors(user_page)
    @handle_db_errors
    def ban(self, request, user_id):
        form = ReasonViewModel(request.POST)
        if not form.is_valid():
            messages.error(request, "Motivul blocării este obligatoriu (cel puțin 5 caractere).")
        else:
            self.users.ban(user_id, form.cleaned_data["reason"])
            messages.success(request, "Utilizatorul a fost blocat.")
        return redirect(user_page(user_id))

    @post_only
    @service_errors(user_page)
    @handle_db_errors
    def unban(self, request, user_id):
        self.users.unban(user_id)
        messages.success(request, "Utilizatorul a fost reactivat.")
        return redirect(user_page(user_id))

    @get_or_post
    def user_create(self, request):
        return self._user_form(request, None)

    @get_or_post
    def user_edit(self, request, user_id):
        return self._user_form(request, user_id)

    @handle_db_errors
    def _user_form(self, request, user_id):
        user = self.users.get(user_id) if user_id else None
        if request.method == "POST":
            form = UserViewModel(request.POST, user_id=user_id)
            if form.is_valid():
                saved = self.users.update(user_id, form.cleaned_data) if user_id else self.users.create(form.cleaned_data)
                messages.success(request, f"Utilizatorul „{saved.username}” a fost {'modificat' if user_id else 'creat'}.")
                return redirect(user_page(saved.id))
        else:
            form = UserViewModel.from_entity(user) if user else UserViewModel()
        return render(request, TEMPLATES + "user_form.html", {
            "form": form, "title": "Utilizator nou" if user is None else f"Editare: {user.username}", "nav": "users"})

    @post_only
    @service_errors(user_page)
    @handle_db_errors
    def user_delete(self, request, user_id):
        self.users.delete(user_id)
        messages.success(request, "Utilizatorul a fost șters (logic); poate fi restaurat din lista cu utilizatori șterși.")
        return redirect("admin_users")

    @post_only
    @service_errors(user_page)
    @handle_db_errors
    def user_restore(self, request, user_id):
        self.users.restore(user_id)
        messages.success(request, "Utilizatorul a fost restaurat.")
        return redirect(user_page(user_id))
