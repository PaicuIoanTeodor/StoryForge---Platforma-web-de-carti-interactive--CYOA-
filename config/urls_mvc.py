"""Modul „mvc”: doar paginile (MVC + zona de administrare + aplicația Vue). Se publică pe gazda proiect-mvc-demo.com."""
from web_mvc.urls import admin_patterns, page_patterns

urlpatterns = page_patterns + admin_patterns
