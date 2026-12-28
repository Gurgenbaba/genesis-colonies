#!/usr/bin/env python3
"""GC-950B: Generate codex catalog, locale keys, and Discord exports from Master Docs.

German texts come from the Player Article blocks in docs/, English texts from
scripts/codex_en_content.py. The other six languages are written by hand in
locales/*.json and are left alone. Only ``--translate`` / ``--translate-only``
replaces them with machine translations.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "locales"
GENERATED = ROOT / "generated" / "codex"
DOCS_EXPORT = ROOT / "docs" / "export" / "discord"

# UI chrome — all supported locales (article body: de + en, others fall back to en via i18n)
CODEX_UI: dict[str, dict[str, str]] = {
    "codex_title": {
        "de": "Genesis Codex",
        "en": "Genesis Codex",
        "fr": "Codex Genesis",
        "es": "Códice Genesis",
        "pl": "Kodeks Genesis",
        "tr": "Genesis Codex",
        "ru": "Кодекс Genesis",
        "pt": "Codex Genesis",
    },
    "codex_short": {
        "de": "Codex",
        "en": "Codex",
        "fr": "Codex",
        "es": "Códice",
        "pl": "Kodeks",
        "tr": "Codex",
        "ru": "Кодекс",
        "pt": "Codex",
    },
    "codex_intro": {
        "de": "Alles Wichtige über dein Imperium. Neue Themen öffnen sich beim Spielen.",
        "en": "Everything important about your empire. New topics open as you play.",
        "fr": "L'essentiel sur ton empire. De nouveaux sujets s'ouvrent en jouant.",
        "es": "Todo lo importante sobre tu imperio. Se abren temas nuevos mientras juegas.",
        "pl": "Wszystko, co ważne o twoim imperium. Nowe tematy otwierają się podczas gry.",
        "tr": "İmparatorluğun hakkında önemli her şey. Oynadıkça yeni konular açılır.",
        "ru": "Всё важное о твоей империи. Новые темы открываются по ходу игры.",
        "pt": "Tudo o que importa sobre o seu império. Novos temas se abrem enquanto você joga.",
    },
    "codex_learn_more": {
        "de": "Mehr erfahren",
        "en": "Learn more",
        "fr": "En savoir plus",
        "es": "Más información",
        "pl": "Dowiedz się więcej",
        "tr": "Daha fazla",
        "ru": "Подробнее",
        "pt": "Saiba mais",
    },
    "codex_locked": {
        "de": "Gesperrt",
        "en": "Locked",
        "fr": "Verrouillé",
        "es": "Bloqueado",
        "pl": "Zablokowane",
        "tr": "Kilitli",
        "ru": "Закрыто",
        "pt": "Bloqueado",
    },
    "codex_locked_preview_title": {
        "de": "Kurzüberblick",
        "en": "Quick overview",
        "fr": "Aperçu",
        "es": "Resumen rápido",
        "pl": "Krótki przegląd",
        "tr": "Kısa özet",
        "ru": "Краткий обзор",
        "pt": "Visão rápida",
    },
    "codex_related_title": {
        "de": "Verwandte Systeme",
        "en": "Related systems",
        "fr": "Systèmes liés",
        "es": "Sistemas relacionados",
        "pl": "Powiązane systemy",
        "tr": "İlgili sistemler",
        "ru": "Связанные системы",
        "pt": "Sistemas relacionados",
    },
    "codex_faq_title": {
        "de": "Häufige Fragen",
        "en": "FAQ",
        "fr": "FAQ",
        "es": "Preguntas frecuentes",
        "pl": "FAQ",
        "tr": "SSS",
        "ru": "FAQ",
        "pt": "FAQ",
    },
    "codex_commander_tip_title": {
        "de": "Commander-Tipp",
        "en": "Commander tip",
        "fr": "Conseil du commandant",
        "es": "Consejo del comandante",
        "pl": "Wskazówka dowódcy",
        "tr": "Komutan ipucu",
        "ru": "Совет командера",
        "pt": "Dica do comandante",
    },
    "codex_commander_tip_new": {
        "de": "Neu",
        "en": "New",
        "fr": "Nouveau",
        "es": "Nuevo",
        "pl": "Nowy",
        "tr": "Yeni",
        "ru": "Новое",
        "pt": "Novo",
    },
    "codex_band_I": {
        "de": "Erste Stunde",
        "en": "First hour",
        "fr": "Première heure",
        "es": "Primera hora",
        "pl": "Pierwsza godzina",
        "tr": "İlk saat",
        "ru": "Первый час",
        "pt": "Primeira hora",
    },
    "codex_band_II": {
        "de": "Frühes Imperium",
        "en": "Early empire",
        "fr": "Empire naissant",
        "es": "Imperio temprano",
        "pl": "Wczesne imperium",
        "tr": "Erken imparatorluk",
        "ru": "Ранняя империя",
        "pt": "Império inicial",
    },
    "codex_band_III": {
        "de": "Einsätze",
        "en": "Operations",
        "fr": "Opérations",
        "es": "Operaciones",
        "pl": "Operacje",
        "tr": "Operasyonlar",
        "ru": "Операции",
        "pt": "Operações",
    },
    "codex_band_IV": {
        "de": "Endgame",
        "en": "Endgame",
        "fr": "Fin de partie",
        "es": "Fase final",
        "pl": "Późna gra",
        "tr": "Son oyun",
        "ru": "Поздняя игра",
        "pt": "Fase final",
    },
    "codex_context_help": {
        "de": "Hilfe",
        "en": "Help",
        "fr": "Aide",
        "es": "Ayuda",
        "pl": "Pomoc",
        "tr": "Yardım",
        "ru": "Помощь",
        "pt": "Ajuda",
    },
    "codex_section_summary": {
        "de": "Kurzfassung",
        "en": "Summary",
        "fr": "Résumé",
        "es": "Resumen",
        "pl": "Podsumowanie",
        "tr": "Özet",
        "ru": "Кратко",
        "pt": "Resumo",
    },
    "codex_section_why": {
        "de": "Warum wichtig",
        "en": "Why it matters",
        "fr": "Pourquoi c'est important",
        "es": "Por qué importa",
        "pl": "Dlaczego to ważne",
        "tr": "Neden önemli",
        "ru": "Зачем это",
        "pt": "Por que importa",
    },
    "codex_section_how": {
        "de": "Wie es funktioniert",
        "en": "How it works",
        "fr": "Comment ça marche",
        "es": "Cómo funciona",
        "pl": "Jak to działa",
        "tr": "Nasıl çalışır",
        "ru": "Как это работает",
        "pt": "Como funciona",
    },
    "codex_article_unavailable": {
        "de": "Dieser Codex-Eintrag ist noch nicht verfügbar.",
        "en": "This codex entry is not available yet.",
        "fr": "Cette entrée du codex n'est pas encore disponible.",
        "es": "Esta entrada del códice aún no está disponible.",
        "pl": "Ten wpis kodeksu nie jest jeszcze dostępny.",
        "tr": "Bu codex girişi henüz kullanılamıyor.",
        "ru": "Эта запись кодекса ещё недоступна.",
        "pt": "Esta entrada do codex ainda não está disponível.",
    },
    "codex_unlock_generic": {
        "de": "Entwickle dein Imperium weiter, um dieses Thema freizuschalten.",
        "en": "Develop your empire further to unlock this topic.",
        "fr": "Continue à développer ton empire pour débloquer ce sujet.",
        "es": "Sigue desarrollando tu imperio para desbloquear este tema.",
        "pl": "Rozwijaj dalej imperium, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için imparatorluğunu geliştirmeye devam et.",
        "ru": "Развивай империю дальше, чтобы открыть эту тему.",
        "pt": "Continue desenvolvendo seu império para liberar este tema.",
    },
    "codex_unlock_building": {
        "de": "Baue das benötigte Gebäude auf dem ausgewählten Planeten.",
        "en": "Build the required building on the selected planet.",
        "fr": "Construis le bâtiment nécessaire sur la planète sélectionnée.",
        "es": "Construye el edificio necesario en el planeta seleccionado.",
        "pl": "Zbuduj wymagany budynek na wybranej planecie.",
        "tr": "Gerekli binayı seçili gezegende kur.",
        "ru": "Построй нужное здание на выбранной планете.",
        "pt": "Construa o edifício necessário no planeta selecionado.",
    },
    "codex_unlock_route_visit": {
        "de": "Besuche die passende Seite, um dieses Thema freizuschalten.",
        "en": "Visit the matching page to unlock this topic.",
        "fr": "Visite la page correspondante pour débloquer ce sujet.",
        "es": "Visita la página correspondiente para desbloquear este tema.",
        "pl": "Odwiedź właściwą stronę, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için ilgili sayfayı ziyaret et.",
        "ru": "Зайди на нужную страницу, чтобы открыть эту тему.",
        "pt": "Visite a página certa para liberar este tema.",
    },
    "codex_unlock_first_fleet": {
        "de": "Schick deine erste Flotte los, um dieses Thema freizuschalten.",
        "en": "Send your first fleet to unlock this topic.",
        "fr": "Envoie ta première flotte pour débloquer ce sujet.",
        "es": "Envía tu primera flota para desbloquear este tema.",
        "pl": "Wyślij pierwszą flotę, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için ilk filonu gönder.",
        "ru": "Отправь первый флот, чтобы открыть эту тему.",
        "pt": "Envie sua primeira frota para liberar este tema.",
    },
    "codex_unlock_expansion_teaser": {
        "de": "Bring deine Heimatwelt auf Entwicklungsstufe 5.",
        "en": "Bring your homeworld to development stage 5.",
        "fr": "Amène ton monde natal au stade de développement 5.",
        "es": "Lleva tu mundo natal a la etapa de desarrollo 5.",
        "pl": "Doprowadź świat macierzysty do etapu rozwoju 5.",
        "tr": "Ana dünyanı 5. gelişim aşamasına getir.",
        "ru": "Доведи родной мир до этапа развития 5.",
        "pt": "Leve seu mundo natal ao estágio de desenvolvimento 5.",
    },
    "codex_unlock_fleet_teaser": {
        "de": "Baue eine Orbitalwerft, um dieses Thema freizuschalten.",
        "en": "Build an Orbital Shipyard to unlock this topic.",
        "fr": "Construis un Chantier naval orbital pour débloquer ce sujet.",
        "es": "Construye un Astillero orbital para desbloquear este tema.",
        "pl": "Zbuduj Stocznię orbitalną, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Yörünge Tersanesi kur.",
        "ru": "Построй здание «Орбитальная верфь», чтобы открыть эту тему.",
        "pt": "Construa um Estaleiro orbital para liberar este tema.",
    },
    "codex_unlock_defense_teaser": {
        "de": "Baue eine Verteidigungsfabrik, um dieses Thema freizuschalten.",
        "en": "Build a Defense Factory to unlock this topic.",
        "fr": "Construis une Usine de défense pour débloquer ce sujet.",
        "es": "Construye una Fábrica de defensa para desbloquear este tema.",
        "pl": "Zbuduj Fabrykę obrony, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Savunma Fabrikası kur.",
        "ru": "Построй Оборонный завод, чтобы открыть эту тему.",
        "pt": "Construa uma Fábrica de defesa para liberar este tema.",
    },
    "codex_unlock_combat_teaser": {
        "de": "Schick deine erste Flotte los, um dieses Thema freizuschalten.",
        "en": "Send your first fleet to unlock this topic.",
        "fr": "Envoie ta première flotte pour débloquer ce sujet.",
        "es": "Envía tu primera flota para desbloquear este tema.",
        "pl": "Wyślij pierwszą flotę, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için ilk filonu gönder.",
        "ru": "Отправь первый флот, чтобы открыть эту тему.",
        "pt": "Envie sua primeira frota para liberar este tema.",
    },
    "codex_unlock_trader_teaser": {
        "de": "Besuche den Trader Hub, um dieses Thema freizuschalten.",
        "en": "Visit the Trader Hub to unlock this topic.",
        "fr": "Visite le Centre de commerce pour débloquer ce sujet.",
        "es": "Visita el Centro comercial para desbloquear este tema.",
        "pl": "Odwiedź Centrum handlowe, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Ticaret Merkezi sayfasını ziyaret et.",
        "ru": "Зайди в Торговый центр, чтобы открыть эту тему.",
        "pt": "Visite o Centro comercial para liberar este tema.",
    },
    "codex_unlock_ascension_teaser": {
        "de": "Bring deine Heimatwelt auf Entwicklungsstufe 15.",
        "en": "Bring your homeworld to development stage 15.",
        "fr": "Amène ton monde natal au stade de développement 15.",
        "es": "Lleva tu mundo natal a la etapa de desarrollo 15.",
        "pl": "Doprowadź świat macierzysty do etapu rozwoju 15.",
        "tr": "Ana dünyanı 15. gelişim aşamasına getir.",
        "ru": "Доведи родной мир до этапа развития 15.",
        "pt": "Leve seu mundo natal ao estágio de desenvolvimento 15.",
    },
    "codex_unlock_command_map_teaser": {
        "de": "Bring deine Heimatwelt auf Entwicklungsstufe 5.",
        "en": "Bring your homeworld to development stage 5.",
        "fr": "Amène ton monde natal au stade de développement 5.",
        "es": "Lleva tu mundo natal a la etapa de desarrollo 5.",
        "pl": "Doprowadź świat macierzysty do etapu rozwoju 5.",
        "tr": "Ana dünyanı 5. gelişim aşamasına getir.",
        "ru": "Доведи родной мир до этапа развития 5.",
        "pt": "Leve seu mundo natal ao estágio de desenvolvimento 5.",
    },
    "codex_unlock_expeditions_teaser": {
        "de": "Bring deine Heimatwelt auf Entwicklungsstufe 10.",
        "en": "Bring your homeworld to development stage 10.",
        "fr": "Amène ton monde natal au stade de développement 10.",
        "es": "Lleva tu mundo natal a la etapa de desarrollo 10.",
        "pl": "Doprowadź świat macierzysty do etapu rozwoju 10.",
        "tr": "Ana dünyanı 10. gelişim aşamasına getir.",
        "ru": "Доведи родной мир до этапа развития 10.",
        "pt": "Leve seu mundo natal ao estágio de desenvolvimento 10.",
    },
    "codex_unlock_logistics_teaser": {
        "de": "Baue eine Orbitalwerft, um dieses Thema freizuschalten.",
        "en": "Build an Orbital Shipyard to unlock this topic.",
        "fr": "Construis un Chantier naval orbital pour débloquer ce sujet.",
        "es": "Construye un Astillero orbital para desbloquear este tema.",
        "pl": "Zbuduj Stocznię orbitalną, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Yörünge Tersanesi kur.",
        "ru": "Построй здание «Орбитальная верфь», чтобы открыть эту тему.",
        "pt": "Construa um Estaleiro orbital para liberar este tema.",
    },
    "codex_unlock_strategic_worlds_teaser": {
        "de": "Bring deine Heimatwelt auf Entwicklungsstufe 15.",
        "en": "Bring your homeworld to development stage 15.",
        "fr": "Amène ton monde natal au stade de développement 15.",
        "es": "Lleva tu mundo natal a la etapa de desarrollo 15.",
        "pl": "Doprowadź świat macierzysty do etapu rozwoju 15.",
        "tr": "Ana dünyanı 15. gelişim aşamasına getir.",
        "ru": "Доведи родной мир до этапа развития 15.",
        "pt": "Leve seu mundo natal ao estágio de desenvolvimento 15.",
    },
    "codex_unlock_diplomacy_teaser": {
        "de": "Besuche Galaktische Politik, um dieses Thema freizuschalten.",
        "en": "Visit Galactic Politics to unlock this topic.",
        "fr": "Visite Politique Galactique pour débloquer ce sujet.",
        "es": "Visita Política galáctica para desbloquear este tema.",
        "pl": "Odwiedź stronę Polityka galaktyczna, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Galaktik Politika sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Галактическая политика», чтобы открыть эту тему.",
        "pt": "Visite Política Galáctica para liberar este tema.",
    },
    "codex_unlock_imperial_directives_teaser": {
        "de": "Besuche Imperiale Direktiven, um dieses Thema freizuschalten.",
        "en": "Visit Imperial Directives to unlock this topic.",
        "fr": "Visite Directives impériales pour débloquer ce sujet.",
        "es": "Visita Directivas imperiales para desbloquear este tema.",
        "pl": "Odwiedź stronę Dyrektywy imperialne, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için İmparatorluk Direktifleri sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Имперские директивы», чтобы открыть эту тему.",
        "pt": "Visite Diretivas imperiais para liberar este tema.",
    },
    "codex_unlock_ranking_teaser": {
        "de": "Besuche das Ranking, um dieses Thema freizuschalten.",
        "en": "Visit the Ranking to unlock this topic.",
        "fr": "Visite le Classement pour débloquer ce sujet.",
        "es": "Visita la Clasificación para desbloquear este tema.",
        "pl": "Odwiedź Ranking, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Sıralama sayfasını ziyaret et.",
        "ru": "Зайди в Рейтинг, чтобы открыть эту тему.",
        "pt": "Visite a Classificação para liberar este tema.",
    },
    "codex_unlock_auction_teaser": {
        "de": "Besuche das Auktionshaus, um dieses Thema freizuschalten.",
        "en": "Visit the Auction House to unlock this topic.",
        "fr": "Visite l'Hôtel des ventes pour débloquer ce sujet.",
        "es": "Visita la Casa de subastas para desbloquear este tema.",
        "pl": "Odwiedź Dom aukcyjny, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Müzayede Evi sayfasını ziyaret et.",
        "ru": "Зайди в Аукционный дом, чтобы открыть эту тему.",
        "pt": "Visite a Casa de leilões para liberar este tema.",
    },
    "codex_unlock_referrals_teaser": {
        "de": "Besuche Empfehlungen, um dieses Thema freizuschalten.",
        "en": "Visit Referrals to unlock this topic.",
        "fr": "Visite Parrainage pour débloquer ce sujet.",
        "es": "Visita Invitaciones para desbloquear este tema.",
        "pl": "Odwiedź stronę Polecenia, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Davetler sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Приглашения», чтобы открыть эту тему.",
        "pt": "Visite Indicações para liberar este tema.",
    },
    "codex_unlock_influence_teaser": {
        "de": "Bring deine Heimatwelt auf Entwicklungsstufe 10.",
        "en": "Bring your homeworld to development stage 10.",
        "fr": "Amène ton monde natal au stade de développement 10.",
        "es": "Lleva tu mundo natal a la etapa de desarrollo 10.",
        "pl": "Doprowadź świat macierzysty do etapu rozwoju 10.",
        "tr": "Ana dünyanı 10. gelişim aşamasına getir.",
        "ru": "Доведи родной мир до этапа развития 10.",
        "pt": "Leve seu mundo natal ao estágio de desenvolvimento 10.",
    },
    "codex_unlock_alliance_teaser": {
        "de": "Besuche die Seite Allianz, um dieses Thema freizuschalten.",
        "en": "Visit your Alliance page to unlock this topic.",
        "fr": "Visite la page Alliance pour débloquer ce sujet.",
        "es": "Visita la página Alianza para desbloquear este tema.",
        "pl": "Odwiedź stronę Sojusz, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için İttifak sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Альянс», чтобы открыть эту тему.",
        "pt": "Visite a página Aliança para liberar este tema.",
    },
    "codex_unlock_asteroids_teaser": {
        "de": "Öffne die Galaxie, um dieses Thema freizuschalten.",
        "en": "Open the Galaxy to unlock this topic.",
        "fr": "Ouvre la Galaxie pour débloquer ce sujet.",
        "es": "Abre la Galaxia para desbloquear este tema.",
        "pl": "Otwórz stronę Galaktyka, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Gökada sayfasını aç.",
        "ru": "Открой страницу «Галактика», чтобы открыть эту тему.",
        "pt": "Abra a Galáxia para liberar este tema.",
    },
    "codex_unlock_case_battles_teaser": {
        "de": "Öffne dein Inventar, um dieses Thema freizuschalten.",
        "en": "Open your Inventory to unlock this topic.",
        "fr": "Ouvre ton Inventaire pour débloquer ce sujet.",
        "es": "Abre tu Inventario para desbloquear este tema.",
        "pl": "Otwórz Ekwipunek, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Envanter sayfasını aç.",
        "ru": "Открой Инвентарь, чтобы открыть эту тему.",
        "pt": "Abra seu Inventário para liberar este tema.",
    },
    "codex_unlock_collector_exchange_teaser": {
        "de": "Besuche den Trader Hub, um dieses Thema freizuschalten.",
        "en": "Visit the Trader Hub to unlock this topic.",
        "fr": "Visite le Centre de commerce pour débloquer ce sujet.",
        "es": "Visita el Centro comercial para desbloquear este tema.",
        "pl": "Odwiedź Centrum handlowe, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Ticaret Merkezi sayfasını ziyaret et.",
        "ru": "Зайди в Торговый центр, чтобы открыть эту тему.",
        "pt": "Visite o Centro comercial para liberar este tema.",
    },
    "codex_unlock_commander_classes_teaser": {
        "de": "Öffne den Skillbaum, um dieses Thema freizuschalten.",
        "en": "Open the Skill Tree to unlock this topic.",
        "fr": "Ouvre l'Arbre de compétences pour débloquer ce sujet.",
        "es": "Abre el Árbol de habilidades para desbloquear este tema.",
        "pl": "Otwórz Drzewo umiejętności, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Beceri Ağacı sayfasını aç.",
        "ru": "Открой Дерево навыков, чтобы открыть эту тему.",
        "pt": "Abra a Árvore de habilidades para liberar este tema.",
    },
    "codex_unlock_galactic_directives_teaser": {
        "de": "Besuche Galaktische Politik, um dieses Thema freizuschalten.",
        "en": "Visit Galactic Politics to unlock this topic.",
        "fr": "Visite Politique Galactique pour débloquer ce sujet.",
        "es": "Visita Política galáctica para desbloquear este tema.",
        "pl": "Odwiedź stronę Polityka galaktyczna, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Galaktik Politika sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Галактическая политика», чтобы открыть эту тему.",
        "pt": "Visite Política Galáctica para liberar este tema.",
    },
    "codex_unlock_inventory_teaser": {
        "de": "Öffne dein Inventar, um dieses Thema freizuschalten.",
        "en": "Open your Inventory to unlock this topic.",
        "fr": "Ouvre ton Inventaire pour débloquer ce sujet.",
        "es": "Abre tu Inventario para desbloquear este tema.",
        "pl": "Otwórz Ekwipunek, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Envanter sayfasını aç.",
        "ru": "Открой Инвентарь, чтобы открыть эту тему.",
        "pt": "Abra seu Inventário para liberar este tema.",
    },
    "codex_unlock_liveops_retention_teaser": {
        "de": "Besuche Login-Belohnungen, um dieses Thema freizuschalten.",
        "en": "Visit Login Rewards to unlock this topic.",
        "fr": "Visite Récompenses de connexion pour débloquer ce sujet.",
        "es": "Visita Recompensas de acceso para desbloquear este tema.",
        "pl": "Odwiedź stronę Nagrody logowania, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Giriş Ödülleri sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Награды за вход», чтобы открыть эту тему.",
        "pt": "Visite Recompensas de login para liberar este tema.",
    },
    "codex_unlock_pirates_teaser": {
        "de": "Öffne die Galaxie, um dieses Thema freizuschalten.",
        "en": "Open the Galaxy to unlock this topic.",
        "fr": "Ouvre la Galaxie pour débloquer ce sujet.",
        "es": "Abre la Galaxia para desbloquear este tema.",
        "pl": "Otwórz stronę Galaktyka, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Gökada sayfasını aç.",
        "ru": "Открой страницу «Галактика», чтобы открыть эту тему.",
        "pt": "Abra a Galáxia para liberar este tema.",
    },
    "codex_unlock_salvage_teaser": {
        "de": "Öffne die Seite Imperium, um dieses Thema freizuschalten.",
        "en": "Open your Empire page to unlock this topic.",
        "fr": "Ouvre la page Empire pour débloquer ce sujet.",
        "es": "Abre la página Imperio para desbloquear este tema.",
        "pl": "Otwórz stronę Imperium, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için İmparatorluk sayfasını aç.",
        "ru": "Открой страницу «Империя», чтобы открыть эту тему.",
        "pt": "Abra a página Império para liberar este tema.",
    },
    "codex_unlock_shop_identity_teaser": {
        "de": "Besuche den Shop, um dieses Thema freizuschalten.",
        "en": "Visit the Shop to unlock this topic.",
        "fr": "Visite la Boutique pour débloquer ce sujet.",
        "es": "Visita la Tienda para desbloquear este tema.",
        "pl": "Odwiedź Sklep, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Mağaza sayfasını ziyaret et.",
        "ru": "Зайди в Магазин, чтобы открыть эту тему.",
        "pt": "Visite a Loja para liberar este tema.",
    },
    "codex_unlock_story_flag": {
        "de": "Schließe das passende Kapitel in Story Ops ab, um dieses Thema freizuschalten.",
        "en": "Finish the matching chapter in Story Ops to unlock this topic.",
        "fr": "Termine le chapitre correspondant dans Histoire pour débloquer ce sujet.",
        "es": "Termina el capítulo correspondiente de Historia para desbloquear este tema.",
        "pl": "Ukończ właściwy rozdział na stronie Fabuła, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Hikâye sayfasındaki ilgili bölümü bitir.",
        "ru": "Пройди нужную главу на странице «История», чтобы открыть эту тему.",
        "pt": "Conclua o capítulo certo em História para liberar este tema.",
    },
    "codex_unlock_story_ops_teaser": {
        "de": "Öffne Story Ops, um dieses Thema freizuschalten.",
        "en": "Open Story Ops to unlock this topic.",
        "fr": "Ouvre Histoire pour débloquer ce sujet.",
        "es": "Abre Historia para desbloquear este tema.",
        "pl": "Otwórz stronę Fabuła, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Hikâye sayfasını aç.",
        "ru": "Открой страницу «История», чтобы открыть эту тему.",
        "pt": "Abra História para liberar este tema.",
    },
    "codex_unlock_threat_net_teaser": {
        "de": "Baue ein Deep-Space-Radar-Array, um dieses Thema freizuschalten.",
        "en": "Build a Deep-Space Radar Array to unlock this topic.",
        "fr": "Construis un Réseau de radars pour l'espace lointain pour débloquer ce sujet.",
        "es": "Construye un Conjunto de radares del espacio profundo para desbloquear este tema.",
        "pl": "Zbuduj Układ radarowy głębokiej przestrzeni kosmicznej, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Derin Uzay Radar Dizisi kur.",
        "ru": "Построй РЛС дальнего космоса, чтобы открыть эту тему.",
        "pt": "Construa uma Matriz de radar de espaço profundo para liberar este tema.",
    },
    "codex_unlock_titans_teaser": {
        "de": "Besuche den World Boss, um dieses Thema freizuschalten.",
        "en": "Visit the World Boss to unlock this topic.",
        "fr": "Visite le Boss mondial pour débloquer ce sujet.",
        "es": "Visita al Jefe mundial para desbloquear este tema.",
        "pl": "Odwiedź stronę Boss świata, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Dünya Bossu sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Мировой босс», чтобы открыть эту тему.",
        "pt": "Visite o Chefe mundial para liberar este tema.",
    },
    "codex_unlock_vault_raid_teaser": {
        "de": "Baue die Orbital-Kaserne, um dieses Thema freizuschalten.",
        "en": "Build the Orbital Barracks to unlock this topic.",
        "fr": "Construis la Caserne orbitale pour débloquer ce sujet.",
        "es": "Construye los Cuarteles orbitales para desbloquear este tema.",
        "pl": "Zbuduj Koszary orbitalne, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Yörünge Kışlası kur.",
        "ru": "Построй Орбитальные казармы, чтобы открыть эту тему.",
        "pt": "Construa o Quartel Orbital para liberar este tema.",
    },
    "codex_unlock_world_boss_teaser": {
        "de": "Besuche den World Boss, um dieses Thema freizuschalten.",
        "en": "Visit the World Boss to unlock this topic.",
        "fr": "Visite le Boss mondial pour débloquer ce sujet.",
        "es": "Visita al Jefe mundial para desbloquear este tema.",
        "pl": "Odwiedź stronę Boss świata, by odblokować ten temat.",
        "tr": "Bu konuyu açmak için Dünya Bossu sayfasını ziyaret et.",
        "ru": "Зайди на страницу «Мировой босс», чтобы открыть эту тему.",
        "pt": "Visite o Chefe mundial para liberar este tema.",
    },
}

# Shared locale keys outside codex generator (navigation, research aliases).
LOCALE_CORE_PATCHES: dict[str, dict[str, str]] = {
    "back": {
        "de": "Zurück",
        "en": "Back",
        "fr": "Retour",
        "es": "Volver",
        "pl": "Wstecz",
        "tr": "Geri",
        "ru": "Назад",
        "pt": "Voltar",
    },
    "interstellar_expansion": {
        "de": "Interstellare Expansion",
        "en": "Interstellar Expansion",
        "fr": "Expansion interstellaire",
        "es": "Expansión interestelar",
        "pl": "Ekspansja międzygwiezdna",
        "tr": "Yıldızlararası Genişleme",
        "ru": "Межзвёздная экспансия",
        "pt": "Expansão interestelar",
    },
    "options_game_rules_link": {
        "de": "Spielregeln",
        "en": "Game rules",
        "fr": "Règles du jeu",
        "es": "Reglas del juego",
        "pl": "Zasady gry",
        "tr": "Oyun kuralları",
        "ru": "Правила игры",
        "pt": "Regras do jogo",
    },
}

# Legacy building keys still referenced in templates — alias to building_* in DE.
DE_BUILDING_ALIASES: dict[str, str] = {
    "academy": "building_academy",
    "barracks": "building_barracks",
    "command_center": "building_command_center",
    "crystal_mine": "building_crystal_mine",
    "crystal_storage": "building_crystal_storage",
    "defense_factory": "building_defense_factory",
    "geothermal_nexus": "building_geothermal_nexus",
    "metal_mine": "building_metal_mine",
    "metal_storage": "building_metal_storage",
    "nanofactory": "building_nanofactory",
    "planet_core_nexus": "building_planet_core_nexus",
    "radar_array": "building_radar_array",
    "shield_generator": "building_shield_generator",
    "solar_plant": "building_solar_plant",
    "terraformer": "building_terraformer",
    "login_hint": "Melde dich an und übernimm die Kontrolle über deine Kolonie im Genesis-Cluster.",
    "login_password": "Passwort",
    "login_username": "Benutzername",
    "register_btn": "Registrieren",
    "register_hint": "Starte eine neue Kolonie im Genesis-Cluster.",
}

CODEX_UI_KEYS = frozenset(CODEX_UI.keys())
CODEX_ARTICLE_LOCALES = ("fr", "es", "pl", "tr", "ru", "pt")
CODEX_TRANSLATE_LANG = {"fr": "fr", "es": "es", "pl": "pl", "tr": "tr", "ru": "ru", "pt": "pt"}


def _merge_locale_file(locale: str, updates: dict[str, str]) -> int:
    path = LOCALES / f"{locale}.json"
    data: dict[str, str] = {}
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    changed = 0
    for key, value in updates.items():
        if data.get(key) != value:
            data[key] = value
            changed += 1
    # Keep wiki_short as alias for codex in utility bar
    if "codex_short" in updates and locale == "de":
        data["wiki_short"] = updates["codex_short"]
    if "codex_title" in updates and locale == "de":
        data["wiki_title"] = updates["codex_title"]
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return changed


def _apply_locale_core_patches() -> int:
    changed = 0
    for key, per_locale in LOCALE_CORE_PATCHES.items():
        for loc, value in per_locale.items():
            changed += _merge_locale_file(loc, {key: value})
    de_data: dict[str, str] = {}
    de_path = LOCALES / "de.json"
    if de_path.exists():
        with open(de_path, encoding="utf-8") as fh:
            de_data = json.load(fh)
    de_updates: dict[str, str] = {}
    for alias, source in DE_BUILDING_ALIASES.items():
        if alias in de_data:
            continue
        if source in de_data:
            de_updates[alias] = de_data[source]
        elif source in LOCALE_CORE_PATCHES:
            de_updates[alias] = LOCALE_CORE_PATCHES[source]["de"]
    changed += _merge_locale_file("de", de_updates)
    return changed


def _codex_article_keys(en: dict[str, str]) -> list[str]:
    return sorted(k for k in en if k.startswith("codex_") and k not in CODEX_UI_KEYS)


def translate_codex_articles(*, batch_size: int = 20) -> dict[str, int]:
    """Translate codex article body keys from EN into fr/es/pl/pt/ru/tr."""
    from scripts.gc900_translate_locales import translate_batch

    en_path = LOCALES / "en.json"
    with open(en_path, encoding="utf-8") as fh:
        en = json.load(fh)
    keys = _codex_article_keys(en)
    stats: dict[str, int] = {}

    for loc in CODEX_ARTICLE_LOCALES:
        path = LOCALES / f"{loc}.json"
        with open(path, encoding="utf-8") as fh:
            target = json.load(fh)
        for k, v in en.items():
            if k not in target:
                target[k] = v
        changed = 0
        todo = [k for k in keys if k in en]
        print(f"codex translate {loc}: {len(todo)} keys", flush=True)
        for i in range(0, len(todo), batch_size):
            chunk = todo[i : i + batch_size]
            src_texts = [en[k] for k in chunk]
            translated = translate_batch(
                src_texts,
                source="en",
                target=CODEX_TRANSLATE_LANG[loc],
            )
            if len(translated) != len(chunk):
                raise RuntimeError(f"{loc} batch size mismatch: {len(translated)} != {len(chunk)}")
            for key, new_val in zip(chunk, translated):
                if not new_val:
                    continue
                if target.get(key) != new_val:
                    target[key] = new_val
                    changed += 1
            print(
                f"  {loc} batch {i // batch_size + 1}/{(len(todo) + batch_size - 1) // batch_size}",
                flush=True,
            )
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(target, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        stats[loc] = changed
        print(f"  {loc}: {changed} updates", flush=True)
    return stats


def main() -> int:
    sys.path.insert(0, str(ROOT))
    translate_only = "--translate-only" in sys.argv
    # Opt-in: a normal run must not overwrite the hand-written translations.
    # "--no-translate" is the default now and still wins if someone passes both.
    no_translate = "--no-translate" in sys.argv
    translate = "--translate" in sys.argv and not no_translate
    if translate_only and no_translate:
        print("ERROR: --translate-only and --no-translate are mutually exclusive")
        return 1

    if translate_only:
        patch_total = _apply_locale_core_patches()
        translate_stats = translate_codex_articles()
        print(f"GC-950B: codex article translation only, {patch_total} core patches")
        if translate_stats:
            print("Codex article translations:", translate_stats)
        return 0

    from game.knowledge_parser import (
        build_catalog,
        build_locale_map,
        load_player_articles_from_docs,
    )
    from scripts.codex_en_content import en_locale_keys

    articles = load_player_articles_from_docs()
    if not articles:
        print("ERROR: no player articles found")
        return 1

    catalog = build_catalog(articles)
    de_keys = build_locale_map(articles)
    en_keys = en_locale_keys()

    GENERATED.mkdir(parents=True, exist_ok=True)
    DOCS_EXPORT.mkdir(parents=True, exist_ok=True)

    with open(GENERATED / "catalog.json", "w", encoding="utf-8") as fh:
        json.dump(catalog, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    # Discord exports
    for article in articles:
        codex_id = str((article.get("meta") or {}).get("codex_id") or "")
        discord = (article.get("sections") or {}).get("discord_summary")
        if codex_id and discord:
            (DOCS_EXPORT / f"{codex_id}.md").write_text(str(discord), encoding="utf-8")

    locales = ("de", "en", "fr", "es", "pl", "tr", "ru", "pt")
    total = 0
    for loc in locales:
        ui = {k: v[loc] for k, v in CODEX_UI.items()}
        if loc == "de":
            merged = {**ui, **de_keys}
        elif loc == "en":
            merged = {**ui, **en_keys}
        else:
            # Article bodies are hand-written in the locale file; only sync UI chrome here.
            merged = ui
        total += _merge_locale_file(loc, merged)

    patch_total = _apply_locale_core_patches()
    translate_stats: dict[str, int] = {}
    if translate:
        translate_stats = translate_codex_articles()

    print(
        f"GC-950B: {len(catalog['articles'])} articles, catalog.json written, "
        f"~{total} codex merges, {patch_total} core patches"
    )
    if translate_stats:
        print("Codex article translations:", translate_stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
