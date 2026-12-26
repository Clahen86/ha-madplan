"""Mærkerne på en ret (vegetar, vegansk, fisk, svin, glutenfri, laktosefri, nøddefri) ud fra navn og ingredienser.

Bruges både af tools/lav_retter.py (samlingen) og til de retter, Madplan lærer af AI'en - samme regler for alle.
"""

from __future__ import annotations

import re

GLUTEN = r"\b(franskbrød|toastbrød|naanbrød|butterdej|pasta|pastaskruer|små pastaskruer|linguine|cannelloni|rasp|ramennudler|tarteletter|croutoner|caesardressing|katsusauce|misopasta|tortillachips_x|spaghetti|penne|fusilli|makaroni|lasagneplader|tortillas?|brød|pitabrød|burgerboller|flutes|rugbrød|mel|hvedemel|rugmel|couscous|bulgur|ægnudler|suppenudler|panko|pizzadej|sojasauce|teriyakisauce|gnocchi|falafel|frikadeller|fiskefrikadeller|kødboller|worcestershiresauce|brun sovs|øl)\b"
LAKTOSE = r"\b(mælk|ricotta|tzatziki|caesardressing|kormasauce|fløde|madlavningsfløde|piskefløde|smør|ost|parmesan|revet parmesan|mozzarella|revet mozzarella|cheddar|revet cheddar|cheddar i skiver|feta|halloumi|yoghurt|naturel yoghurt|creme fraiche|hollandaise|remoulade|tikka masala sauce|hvidløgsdressing|burgerdressing|kartoffelmos)\b"
NOEDDER = r"\b(peanuts|peanutbutter|cashew|mandler|valnødder|nødder|pesto|pinjekerner|hasselnødder)\b"
KOED = r"\b(flæskesteg|hamburgerryg|chorizo|pulled pork|kylling|kyllinge\w*|kalkun\w*|svin\w*|hakket|okse\w*|flæsk|stegeflæsk|bacon|medister\w*|pølse|nakke\w*|mørbrad|skinke|pålægsskinke|skinketern|kalv\w*|and\w*bryst|kødboller|oksegullasch|frikadeller|lam\w*|høns\w*|wienerpølser)\b"
FISKR = r"\b(rødspætte\w*|laks\w*|torsk\w*|sej\w*|rejer|fisk\w*|helleflynder|blåmuslinger|muslinger|tun|tun i vand)\b"
AEG = r"\b(æg)\b"
SVIN = r"\b(flæskesteg|hamburgerryg|chorizo|pulled pork|svin\w*|grise\w*|flæsk|stegeflæsk|bacon|medister\w*|pølse|nakke\w*|mørbrad|skinke|pålægsskinke|skinketern|kødboller|frikadeller|wienerpølser)\b"
HONNING = r"\b(honning)\b"

def maerker(navn: str, ing: list[tuple]) -> dict:
    """ing: [(navn, mængde, enhed, basis)]."""
    tekst = " ".join([navn.lower()] + [i[0].lower() for i in ing])
    koed = bool(re.search(KOED, tekst))
    fisk = bool(re.search(FISKR, tekst)) and "fiskesauce" not in " ".join(i[0] for i in ing if re.search(FISKR, i[0])) or any(
        re.search(FISKR, i[0]) and i[0] != "fiskesauce" for i in ing)
    fisk = any(re.search(FISKR, i[0]) and i[0] != "fiskesauce" for i in ing) or bool(re.search(r"\b(rejer|muslinger|laks|torsk|sej|fisk\w*)\b", navn.lower()) and "fiskesauce" not in navn.lower())
    vegetar = not koed and not fisk
    laktose = bool(re.search(LAKTOSE, tekst))
    aeg = bool(re.search(AEG, tekst))
    return {
        "vegetar": vegetar,
        "vegansk": vegetar and not laktose and not aeg and not re.search(HONNING, tekst) and "fiskesauce" not in tekst,
        "fisk": fisk,
        "svin": bool(re.search(SVIN, tekst)),
        "glutenfri": not re.search(GLUTEN, tekst),
        "laktosefri": not laktose,
        "noeddefri": not re.search(NOEDDER, tekst),
    }
