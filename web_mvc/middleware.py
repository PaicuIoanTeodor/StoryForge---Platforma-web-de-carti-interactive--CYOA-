"""Protejează panoul de administrare: doar un administrator autentificat (sesiunea se creează la login) intră pe /admin-panel/."""
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.utils.http import urlencode

from nivel_acces_date.user_accessor import UserAccessor


def session_user(request):
    """Utilizatorul autentificat în browser (id-ul este în sesiune, pus la login) sau None."""
    uid = request.session.get("uid")
    user = request.di_scope.resolve(UserAccessor).get_by_id(uid) if uid else None
    return user if user and user.status != "deleted" else None


class AdminAreaMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/admin-panel/"):
            user = session_user(request)
            if user is None:
                return redirect("/login/?" + urlencode({"next": request.get_full_path()}))
            if user.role != "admin":
                return HttpResponseForbidden("Acces interzis: această zonă este doar pentru administratori. "
                                             "<a href='/'>Înapoi la pagina utilizatorului</a>", content_type="text/html; charset=utf-8")
            request.admin_user = user
        return self.get_response(request)
