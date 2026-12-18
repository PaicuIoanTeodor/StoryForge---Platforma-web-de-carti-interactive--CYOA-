"""API-ul JSON, împărțit pe resurse (un controller = o responsabilitate):

    AuthApiController      /api/login, /api/me
    ShopApiController      planuri, abonamente (upgrade / downgrade / anulare), pachete de tokenuri
    AccountApiController   utilizatori, profil, plăți, tranzacții, notificări
    ReaderApiController    catalog, citire, recenzii, favorite, „Continuă lectura”, raportări
    AuthorApiController    zona autorului: poveștile, capitolele și statisticile proprii
    ForumApiController     subiecte și mesaje
    AdminApiController     moderare (raportări) și cache
    DemoApiController      demonstrația duratelor de viață (doar cu DEMO_MODE)
"""
