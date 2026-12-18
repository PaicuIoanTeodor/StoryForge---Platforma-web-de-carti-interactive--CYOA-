"""Legarea rutelor de controllere prin injectare (echivalentul builder.RegisterApiControllers din laborator).

    api = Routes(ApiController)       # în urls.py
    path("api/plans", api.plans)      # la fiecare cerere controllerul se rezolvă din scope-ul cererii, cu dependențele injectate
"""
from functools import wraps

_CONTROLLERS = []


def registered_controllers():
    return tuple(_CONTROLLERS)


class Routes:

    def __init__(self, controller_class):
        self.controller_class = controller_class
        if controller_class not in _CONTROLLERS:
            _CONTROLLERS.append(controller_class)

    def __getattr__(self, action):
        if action.startswith("__") or not callable(getattr(self.controller_class, action, None)):
            raise AttributeError(action)
        controller_class = self.controller_class

        @wraps(getattr(controller_class, action))
        def view(request, *args, **kwargs):
            controller = request.di_scope.resolve(controller_class)
            return getattr(controller, action)(request, *args, **kwargs)
        return view
