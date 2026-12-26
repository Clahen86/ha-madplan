"""REMA's katalog uden AI: rå varer, ikke smag eller færdigretter; synonymer; pakker, der passer til ugen."""

import datetime
import random

import pytest

from custom_components.madplan import retbank, soeg
from custom_components.madplan.const import STANDARD_REGLER
from custom_components.madplan.planlaegger import _skoen

D = datetime.date(2027, 1, 4)


def _v(navn, strr, pris):
    return {"navn": navn, "str": strr, "priser": [{"pris": pris, "fra": "2026-01-01", "til": "2027-12-31", "kampagne": False}]}


# Navne, størrelser og priser fra REMA's katalog (december 2026)
KATALOG = {
    "96958": _v("Cupnudler oksekød", "65 GR. / REMA 1000", 5.88),
    "97321": _v("Nudler m/oksesmag", "85 GR. / REMA 1000", 2.95),
    "100375": _v("Oksebouillon", "100 GR. / REMA 1000", 5.5),
    "100049": _v("Oksefond", "180 ML.", 20.84),
    "41160": _v("Oksekødssuppe", "1000 GR. / REMA 1000", 20.04),
    "191138": _v("Hundemad m/okse", "1240 GR. / REMA 1000", 15.4),
    "411616": _v("Okse spegepølse", "80 GR. / 3-STJERNET", 19.95),
    "405214": _v("Pastaret m/kalvestrimler", "400 GR. / REMA 1000", 49.0),
    "405238": _v("Ungkvæg i tern", "300 GR. / DANSK UNGKVÆG", 44.95),
    "400171": _v("Hk. oksekød 8-12%", "400 GR. / REMA 1000", 39.95),
    "400552": _v("Hk. gris & kalv 8-12%", "500 GR. / REMA 1000", 29.95),
    "401212": _v("Øko plantehak", "300 GR. / NATURLI", 32.95),
    "413951": _v("Plantepostej klassisk", "200 GR. / HANEGAL, ØKOLOGISK", 18.95),
    "102073": _v("Tyttebær", "275 GR. / FYNBO HYGGELI", 18.95),
    "20758": _v("Letmælk", "250 ML. / ARLA", 3.95),
    "20494": _v("Letmælk 1,5% fedt", "1 LTR. / REMA 1000", 10.95),
    "20500": _v("Letmælk 1,5%", "1 LTR. / ARLA", 12.5),
    "11240": _v("Kakaomælk", "20 CL. / REMA 1000", 3.33),
    "410203": _v("Kyllingebryst", "120 GR. / REMA 1000", 12.95),
    "404954": _v("Kyllingebryst m/bbq", "325 GR. / REMA 1000", 34.95),
    "404995": _v("Kyllingebrystfilet", "450 GR. / REMA 1000", 37.95),
    "100285": _v("Hakkebøf i sovs", "410 GR. / JAKA", 27.19),
    "200455": _v("Humlesovs 6%", "44 CL. / JUICY IPA", 20.0),
}


def find(navn, behov=None):
    vid = soeg.find_vare(KATALOG, navn, D, behov, True)
    return KATALOG[vid]["navn"] if vid else None


@pytest.mark.parametrize("navn", ["oksekød", "oksekød i strimler"])
def test_oksekoed_er_raat_koed(navn):
    assert find(navn, (1040, "g")) == "Ungkvæg i tern"


def test_hakket_oksekoed():
    assert find("hakket oksekød", (1000, "g")) == "Hk. oksekød 8-12%"


@pytest.mark.parametrize(("navn", "vare"), [
    ("hakket grise- og kalvekød", "Hk. gris & kalv 8-12%"),
    ("hakket svine- og kalvekød", "Hk. gris & kalv 8-12%"),
    ("plantefars", "Øko plantehak"),
    ("vegansk fars", "Øko plantehak"),
    ("tyttebærsyltetøj", "Tyttebær"),
])
def test_synonymer(navn, vare):
    assert find(navn, (500, "g")) == vare


def test_maelk_i_literkarton():
    """1,5 l til ugen: en liter-karton, ikke 6 × 250 ml."""
    assert find("mælk", (1500, "ml")) in ("Letmælk 1,5% fedt", "Letmælk 1,5%")
    assert find("letmælk", (1500, "ml")) == "Letmælk 1,5% fedt"


def test_kyllingebryst_ikke_portionspakke_eller_marineret():
    assert find("kyllingebryst", (1040, "g")) == "Kyllingebrystfilet"


def test_ingen_sovs_er_bedre_end_en_forkert():
    assert find("brun sovs") is None


def test_skoen_for_ukendte_varer():
    assert _skoen("Hakket grise- og kalvekød", {"g": 1000}) == 110
    assert _skoen("Tyttebærsyltetøj", {"g": 200}) == 10
    assert _skoen("Noget", {}) is None


def test_plantefars_og_tofu_hoejst_en_gang():
    for seed in range(20):
        uge = retbank.vaelg(list(range(7)), D, {**STANDARD_REGLER, "vegetar": 3}, {}, [], lambda *a: False,
                            rng=random.Random(seed))
        assert sum(1 for r in uge if retbank.erstatning(r)) <= 1, [r["navn"] for r in uge]


def test_vegetarer_maa_gerne_faa_mere_tofu():
    flere = 0
    for seed in range(20):
        uge = retbank.vaelg(list(range(7)), D, {**STANDARD_REGLER, "vegetar": 7}, {}, [], lambda *a: False,
                            rng=random.Random(seed))
        flere += sum(1 for r in uge if retbank.erstatning(r)) > 1
    assert flere


def test_garam_masala_er_ikke_tikka_masala():
    k = {**KATALOG, "1": _v("Tikka masala", "350 GR. / INSPIRING FOOD", 19.2)}
    assert soeg.find_vare(k, "garam masala", D, None, True) is None


def test_almindelige_aeg_foer_oeko():
    k = {**KATALOG, "e1": _v("Økologiske æg", "10 STK. / STR. M/L", 41.95), "e2": _v("Skrabeæg", "15 STK. / STR. S/M", 45.25)}
    assert k[soeg.find_vare(k, "æg", D, (56, "stk"), True)]["navn"] == "Skrabeæg"
