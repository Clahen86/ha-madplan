# Madplan i HACS' standardliste – sådan søger du

Når Madplan står på HACS' standardliste, kan alle finde den ved at søge "Madplan" i HACS – uden at tilføje et
brugerdefineret repository. Repoet er gjort klar; det sidste skal du selv gøre på GitHub (en ansøgning sendes fra din
egen konto).

## 1. Tjek repoet på GitHub

- **Beskrivelse** (øverst til højre på repoets forside → tandhjulet ved *About*), fx:
  `Ugens aftensmad ud fra ugens tilbud i 14 danske kæder – opskrifter, indkøbsliste og priser. Virker uden AI.`
- **Topics** (samme sted): `home-assistant`, `hacs`, `hacs-integration`, `homeassistant-integration`, `madplan`,
  `meal-planner`, `denmark`.
- **Issues** skal være slået til (*Settings → General → Features*).
- Der skal være mindst én **release** (ikke kun et tag) – fx den næste version, du udgiver.
- Fanen **Actions**: workflowet *Validate* (hassfest + HACS) skal være grønt på `main`. Det kører ved hvert push og
  hver mandag.

## 2. Ikonet (brands)

Madplans ikon ligger i `custom_components/madplan/brand/` (`icon.png` 256×256 og `icon@2x.png` 512×512), som
Home Assistant selv viser for brugerdefinerede integrationer.

Fejler HACS-tjekket *brands* alligevel i Actions, så send også ikonet til Home Assistants brands-repo:
1. Fork `https://github.com/home-assistant/brands`.
2. Læg de to filer i `custom_integrations/madplan/` (samme navne).
3. Opret en pull request med titlen `Add Madplan (madplan)`.

## 3. Send ansøgningen

1. Fork `https://github.com/hacs/default`.
2. Åbn filen `integration` og indsæt denne linje i alfabetisk rækkefølge:
   ```
   "Clahen86/ha-madplan",
   ```
3. Opret en pull request. Titel: `Adds new integration [Clahen86/ha-madplan]`
4. Udfyld skabelonen. Forslag til beskrivelsen:

   > Madplan plans the week's dinners from this week's offers in 14 Danish supermarket chains (via eTilbudsavis),
   > with recipes, a shopping list and prices. It works without an AI (a built-in collection of about 400 recipes)
   > and uses Home Assistant's AI Task for new recipes every week when one is configured. Danish UI.
   >
   > - Repository: https://github.com/Clahen86/ha-madplan
   > - Release: <link til den nyeste release>
   > - HACS action and hassfest: green (Actions → Validate)

5. Sæt flueben i tjeklisten, når punkterne ovenfor er opfyldt.

HACS' bot kører de samme tjek. Går alt igennem, bliver den slået sammen af en af HACS' folk – det kan tage fra få
dage til et par uger.
