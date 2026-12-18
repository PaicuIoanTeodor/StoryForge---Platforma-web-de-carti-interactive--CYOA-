"""AdminOverviewController: tablou de bord, moderare (raportări), plăți și audit."""
from django.contrib import messages
from django.shortcuts import redirect, render

from servicii.interfaces import IAdminService, IModerationService
from web_mvc.admin_area.common import TEMPLATES, get_only, post_only, reports_page, service_errors
from web_mvc.controllers import handle_db_errors


class AdminOverviewController:

    def __init__(self, admin: IAdminService, moderation: IModerationService):
        self.admin, self.moderation = admin, moderation

    @get_only
    @handle_db_errors
    def dashboard(self, request):
        return render(request, TEMPLATES + "dashboard.html", {**self.admin.dashboard(), "nav": "dashboard"})

    @get_only
    @handle_db_errors
    def reports_list(self, request):
        status = request.GET.get("status", "open")
        return render(request, TEMPLATES + "reports.html", {
            "reports": self.moderation.list(status if status in ("open", "resolved", "dismissed") else None),
            "status": status, "open_count": self.moderation.count_open(), "nav": "reports"})

    @post_only
    @service_errors(reports_page)
    @handle_db_errors
    def report_resolve(self, request, report_id):
        self.moderation.resolve(report_id, request.admin_user.id, request.POST.get("action"), request.POST.get("note"))
        messages.success(request, "Raportarea a fost soluționată; cititorul a primit o notificare.")
        return redirect("admin_reports")

    @get_only
    @handle_db_errors
    def payments_list(self, request):
        status = request.GET.get("stare") if request.GET.get("stare") in ("succeeded", "failed") else None
        return render(request, TEMPLATES + "payments.html", {"payments": self.admin.list_payments(status), "status": status, "nav": "payments"})

    @get_only
    @handle_db_errors
    def audit_list(self, request):
        return render(request, TEMPLATES + "audit.html", {"logs": self.admin.recent_audit(150), "nav": "audit"})
