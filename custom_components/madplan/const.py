"""Konstanter for Madplan."""

import re

DOMAIN = "madplan"

CONF_AI_ENTITY = "ai_entity"
CONF_INDKOBSLISTE = "indkobsliste"
CONF_AUTO_LISTE = "auto_liste"  # send de manglende varer til indkøbslisten, når en ny madplan er lavet
CONF_NOTIFY = "notify_service"
CONF_BUTIK = "butik"
# Profil (fx en datter, der bor ude): egne regler, egne retter og egne planer. "" = hovedprofilen.
CONF_PROFIL = "profil"
# Salling Group (valgfrit, brugerens egen gratis nøgle): rigtige priser i Netto, føtex og Bilka.
CONF_SALLING_NOEGLE = "salling_noegle"
# REMA 1000-appen (valgfrit, uofficielt): indkøbslisten sendes til appen med brugerens egen REMA-konto.
CONF_REMA_EMAIL = "rema_email"
CONF_REMA_KODE = "rema_kode"
CONF_SALLING_BUTIK = "salling_butik"
CONF_SALLING_BUTIK_NAVN = "salling_butik_navn"
SALLING = {"netto": ("netto", "nettoplus", 10), "foetex": ("foetex", "foetexplus", 15), "bilka": ("bilka", "bilkatogo", 60)}
SALLING_URL = "https://api.sallinggroup.com"

STANDARD_PERSONER = 4
# Familiens regler for madplanen - fælles for alle butikker.
STANDARD_REGLER = {
    "budget": None,  # kr pr. uge for hele familien
    "oeko": False,
    # Salling Group's madspild-varer (ekstra nedsat, kort dato) i de første dage - kræver Salling-nøgle.
    "madspild": False,
    "allergier": [],
    "undgaa": [],
    "vegetar": 0,  # mindst så mange vegetarretter om ugen
    "fisk": 0,
    "max_tid": 40,  # minutter på hverdage
    "max_tid_weekend": 60,  # lørdag og søndag - fx til gryderetter og lasagne
    "husstand": "boernefamilie",  # eller "voksne"
    "koekkener": [],  # yndlingskøkkener, fx ["italiensk", "asiatisk"]
    "faste_dage": [],  # [{"dag": 5, "ret": "pizza"}], dag som indeks i DAGE
    "fri_dage": [],  # dage uden madlavning (fx spiser ude onsdag), indeks i DAGE
    "krav": "",
    "beholdning": [],  # det, I har i forvejen (fx "10 kg hakket oksekød") - planen bruger det gerne
    "niveau": "hverdag",  # hverdag / hygge / gourmet
    "min_varer_ekstra": 3,  # mindst så mange varer, før en ekstra butik bruges (1 = slået fra)
    # Hvor tit familiens egne opskrifter ("Mine retter", eget lager) kommer med.
    "mine_hyppighed": "nogle",  # aldrig / nogle (1 om ugen) / ofte (2-3 om ugen)
    # Mål pr. portion (valgfrit). AI'en skønner kcal og protein for hver ret - det er cirkatal.
    "kcal": None,
    "kostplan": [],
    "protein": None,  # mindst så mange gram
    # Besked aftenen før, når morgendagens ret bruger kød eller fisk fra fryseren ("Det har vi") - til/fra.
    "toe_op": False,
    # Madpakker (til/fra): en ugeplan med frokost til de valgte personer, adskilt fra aftensmaden.
    "madpakker": {"til": False, "personer": [], "dage": [0, 1, 2, 3, 4], "stil": "blandet", "noeddefri": False,
                  "rester": False, "besked": True, "sod_en": True},
    # Hvordan retterne vælges: None = ikke valgt endnu (uden AI, hvis ingen AI er sat op, ellers blandet)
    "kilde": None,
    "kilde_senere": False,  # "Senere" på forsidens kort om valget
    "ai_tjek": None,  # AI'en tjekker den færdige plan (None = til ved blandet og kun AI)
    "gentag_uger": 5,  # en ret kommer tidligst igen efter så mange uger
}

# Butik -> (navn, eTilbudsavis/Tjek dealer-id). Kun REMA har et åbent katalog med normalpriser;
# for de andre kæder bruges REMA's normalpriser som cirkapris for varer, der ikke er på tilbud.
BUTIKKER = {
    "rema1000": ("REMA 1000", "11deC"),
    "netto": ("Netto", "9ba51"),
    "foetex": ("føtex", "bdf5A"),
    "bilka": ("Bilka", "93f13"),
    "lidl": ("Lidl", "71c90"),
    "365discount": ("365discount", "DWZE1w"),
    "kvickly": ("Kvickly", "c1edq"),
    "superbrugsen": ("SuperBrugsen", "0b1e8"),
    "brugsen": ("Brugsen", "d311fg"),
    "meny": ("MENY", "267e1m"),
    "spar": ("SPAR", "88ddE"),
    "lovbjerg": ("Løvbjerg", "65caN"),
    "min_kobmand": ("Min Købmand", "603dfL"),
    "abc_lavpris": ("ABC Lavpris", "70d42L"),
}
STANDARD_BUTIK = "rema1000"

TJEK_CATALOGS_URL = "https://squid-api.tjek.com/v2/catalogs?dealer_ids={dealer}&country_id=DK&limit=100"
TJEK_URL = "https://squid-api.tjek.com/v2/offers?catalog_ids={catalog}&limit=100&offset={offset}"
TJEK_DEALER_OFFERS_URL = "https://squid-api.tjek.com/v2/offers?dealer_ids={dealer}&country_id=DK&limit=100&offset={offset}"
TJEK_DEALER_URL = "https://squid-api.tjek.com/v2/dealers/{dealer}"
REMA_URL = "https://api.digital.rema1000.dk/api/v3/products?per_page=100&page={side}"

SIGNAL_OPDATERET = "madplan_opdateret_{}"
# Fælles aftale med Pligt-pilot og Hus-chat: fyres, når en dag får en kok, og igen kl. 7 på dagen.
EVENT_KOK = "madplan_cook"

DAGE = ["Søndag", "Mandag", "Tirsdag", "Onsdag", "Torsdag", "Fredag", "Lørdag"]
# Varer der aldrig indgår i aftensmad; holder AI-prompten kortere.
IKKE_MAD = re.compile(
    r"vask(?!ed)|skyl|shampoo|balsam|s[æa]be|tandpasta|tandb[øo]rste|deo|bleer|bind|toiletpapir|k[øo]kkenrulle|"
    r"servietter|batteri|led.?p[æa]re|\blys\b|\bposer?\b|folie|film|kattemad|hundemad|katte|hunde|snack|slik|"
    r"chokolade|vingummi|lakrids|chips|kiks|kage|\bis\b|sodavand|cola|energidrik|\b[øo]l\b|\bvin\b|spiritus|"
    r"vodka|\bgin\b|\brom\b|whisky|cider|kaffe|\bte\b|kapsler|tyggegummi|plaster|creme|lotion|barber|mascara|"
    r"neglelak|rengøring|klud|\bsvamp\b|(skure|stål|mirakel)svamp|ståluld|affaldsposer|fryseposer|gave|blomst|"
    r"kalender|legetøj|hot wheels|lego|stueplante|potteplante|\bplante\b|kaktus|roser\b|amaryllis|moppe|duracell|mundpleje|colgate|"
    r"tena\b|libresse|garn\b|samlealbum|\bpapir\b|bagepapir|biotex|vanish|fyrfadslys|kronelys|stearin|affaldssæk|livol|"
    r"tandpleje|hårpleje|kropspleje|bodylotion|vaskemiddel|opvask|piratos",
    re.IGNORECASE,
)
# Aviser uden madvarer springes over (Bilka har fx legetøjs- og elektronikkataloger).
IKKE_MAD_AVIS = re.compile(r"non.?food|legetøj|beauty|vin|elektronik|prosonic|tekstil|bolig|have\b|jul\b|gaver", re.IGNORECASE)
HISTORIK_UGER = 13
UNDGAA_UGER = 4
MAKS_MINE_RETTER = 40
# En egen opskrift. Ingredienser og fremgangsmåde er familiens egen tekst, én linje pr. ting.
NY_MIN_RET = {"navn": "", "aktiv": True, "dage": 1, "portioner": 4, "link": "", "noter": "", "ingredienser": "", "fremgangsmaade": ""}
KATALOG_MAX_ALDER = 6 * 86400
