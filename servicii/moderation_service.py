"""ModerationService – coada de moderare a administratorului: o raportare se respinge, se rezolvă blocând povestea
sau se rezolvă blocând autorul. Cititorul care a raportat primește o notificare."""

from servicii import events as ev
from servicii.dto import report_dto
from servicii.exceptions import BusinessValidationError, NotFoundError
from nivel_acces_date.report_accessor import ReportAccessor
from servicii.interfaces import IEventBus, IModerationService, IStoryService, IUserService
from servicii.log import get_logger, logged

logger = get_logger("ModerationService")
ACTIONS = {"dismiss": "respinsă", "block_story": "rezolvată: povestea a fost blocată", "ban_author": "rezolvată: autorul a fost blocat"}


@logged
class ModerationService(IModerationService):

    def __init__(self, reports: ReportAccessor, stories_service: IStoryService, users: IUserService, bus: IEventBus):
        self.reports, self.stories, self.users, self.bus = reports, stories_service, users, bus

    def list(self, status=None):
        return self.reports.get_all(status)

    def count_open(self):
        return self.reports.count_open()

    def resolve(self, report_id, admin_id, action, note=""):
        report = self.reports.get_by_id(report_id)
        if report is None:
            raise NotFoundError("Raportarea nu există.")
        if report.status != "open":
            raise BusinessValidationError("Raportarea a fost deja soluționată.")
        if action not in ACTIONS:
            raise BusinessValidationError("Acțiune necunoscută.")
        note = (note or "").strip()
        if action != "dismiss" and len(note) < 5:
            raise BusinessValidationError("Scrie motivul (minim 5 caractere); îl vede autorul.")
        same_story = self.reports.open_for_story(report.story_id)
        if action == "block_story" and not report.story.is_blocked:
            self.stories.block(report.story_id, note)
        elif action == "ban_author":
            if report.story.author.status != "suspended":
                self.users.ban(report.story.author_id, note)
        status = "dismissed" if action == "dismiss" else "resolved"
        targets = [report] if action == "dismiss" else same_story            # blocarea rezolvă toate raportările deschise ale poveștii
        for r in targets:
            self.reports.resolve(r.id, status, admin_id, note or None)
            self.bus.publish(ev.Event(ev.REPORT_RESOLVED, "report", r.id, ACTIONS[action], r.reporter_id, {"title": report.story.title}))
        logger.info("Raportare %s soluționată: %s", report_id, action)
        return [report_dto(self.reports.get_by_id(r.id)) for r in targets]
