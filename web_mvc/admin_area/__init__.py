"""Zona de administrare (MVC), împărțită în trei controllere cu câte o responsabilitate:

    AdminOverviewController   tablou de bord, raportări (moderare), plăți, audit
    AdminUsersController      utilizatori: listă, detalii, CRUD, ban cu motiv, ștergere logică
    AdminStoriesController    povești și capitole: CRUD, blocare cu motiv, ștergere logică
Toate citesc și scriu exclusiv prin nivelul Services (interfețe injectate prin constructor).
"""
