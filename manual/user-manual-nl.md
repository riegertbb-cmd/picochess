# Handleiding van de PicoChess-webclient

Eerste versie, Nederlands

Vertaald met Claude (AI van Anthropic), GPL-3.0-or-later; nog niet door een moedertaalspreker gelezen.

Deze handleiding beschrijft de moderne PicoChess-webclient en de menu-items
ervan. Dit is de vertaling van de Engelse handleiding; de Engelse tekst is
bedoeld als brontekst voor latere vertalingen.

## 1. Wat PicoChess doet

Met PicoChess kun je tegen een schaakengine spelen, stellingen analyseren,
partijen naspelen, een fysiek elektronisch schaakbord gebruiken en de partij
bedienen vanuit een webbrowser.

Een kenmerkende eigenschap van PicoChess is de ruime keuze aan engines. Het menu
Modern bevat actuele engines, terwijl het menu Retro engines van klassieke
schaakcomputers bevat, waaronder emulaties op basis van MAME. Zo kun je spelen
en analyseren met veel verschillende enginepersoonlijkheden en historische
speelstijlen.

Je kunt de lijst met engines ook uitbreiden met je eigen moderne of
retro-engines door een uitvoerbaar enginebestand en de bijbehorende configuratie
toe te voegen. Zie de sectie **How to add more engines?** in de README voor de
installatiedetails.

De webclient is handig op een Raspberry Pi-touchscreen, een tablet, een telefoon
of een computer in hetzelfde netwerk. Sommige functies zijn vooral bedoeld voor
fysieke e-borden, en sommige vooral voor gebruik via alleen het web. In de
menubeschrijvingen hieronder worden deze verschillen genoemd waar ze van belang
zijn.

## 2. De belangrijkste onderdelen van de webclient

### Schaakbord

Het schaakbord toont de huidige stelling van de partij. In de modus met alleen
het web kun je stukken verzetten op het webbord. Als een fysiek e-bord is
aangesloten, komen de echte zetten normaal gesproken van het e-bord en
weerspiegelt het webbord de partij.

### Klokgebied

Het klokgebied toont de tijd, meldingen van de engine, analysemeldingen en korte
statusmeldingen. Tijdens een partij toont het normaal gesproken de resterende
tijd van beide spelers. In sommige analysemodi kan het in plaats daarvan de
beste zet, score of zoekdiepte van de engine tonen.

### Snelknoppen

De snelknoppen bij de klok geven snel toegang tot veelgebruikte acties, zoals
pauzeren of hervatten, hint, evaluatie en kanten wisselen. De knop voor
pauze/afspelen hangt af van de situatie:

- tijdens je eigen bedenktijd zet hij de klok op pauze;
- tijdens een pauze hervat hij de partij;
- terwijl de engine nadenkt, vraagt hij de engine om nu te zetten;
- als een zet van de engine op het bord wacht, kan hij een andere zet vragen;
- tijdens PGN afspelen pauzeert of hervat hij het afspelen.

### PGN-zettenlijst

De PGN-zettenlijst toont het verloop van de zetten. Als je op een zet in de
lijst klikt, wordt die stelling op het webbord geselecteerd. Dit is handig voor
nabeschouwing, analyse en de functie Stelling > Stelling zetten.

### Analysegebied

Het analysegebied kan de analyse van de PicoChess-backend tonen en, als dat is
ingeschakeld, de Stockfish-analyse in de browser. De backendanalyse komt van
PicoChess of PicoTutor. De browseranalyse draait in de webbrowser en kan extra
CPU gebruiken op het apparaat dat de webpagina toont.

### Tabbladen voor openingsboek en partijen

Het oudere gebied met tabbladen bevat nog steeds nuttige informatie, zoals
zetten uit het openingsboek, analyseregels, informatie van de bewaker en
hulpmiddelen om partijen te zoeken of met PGN te werken.

### Hoofdmenu

Open het hoofdmenu met de menuknop in de webclient. Het moderne menu is
ingedeeld in tegels:

- Modus
- Engine
- Tijd
- Engineboek
- Tutor
- Stelling
- Partij
- Systeem
- Weergave

Elke tegel opent een groep verwante instellingen of acties.

## 3. Een gewone partij beginnen

### Met een fysiek e-bord

1. Sluit het e-bord aan en zet het aan.
2. Zet de stukken in de normale beginstelling.
3. Kies de engine, tijdcontrole en speelmodus als je die wilt wijzigen.
4. Begin door een zet te doen op het fysieke bord, of gebruik de klok of de
   webknoppen om PicoChess als eerste te laten zetten.

Als het bord fysiek wordt teruggezet in de normale beginstelling, beschouwt
PicoChess dat als een nieuwe partij.

### Zonder fysiek e-bord

1. Stel zo nodig het E-bordtype in op Geen.
2. Gebruik het webbord om zetten te doen.
3. Kies de modus, engine en tijdinstellingen in het webmenu.

### Kiezen wie begint

Als je in de modus Spelen aan zet bent, doe je een zet. Wil je dat de engine
eerst zet, gebruik dan Kanten wisselen of de knop voor pauze/afspelen,
afhankelijk van de huidige toestand van de partij.

## 4. Basisadvies bij het spelen

- Wacht tot PicoChess klaar is met zijn meldingen voordat je de volgende fysieke
  zet doet.
- Als een zet van de engine wordt getoond, voer die zet dan uit op het e-bord,
  tenzij je om een andere zet vraagt.
- Als het webbord en het fysieke bord niet meer gelijklopen, gebruik dan het
  menu Stelling om ze opnieuw te synchroniseren.
- Bij een fysiek e-bord telt de werkelijke plaatsing van de stukken. Het webbord
  is bedoeld voor weergave en bediening en is niet de bron van de fysieke
  werkelijkheid.

## 5. Menu Modus

Het menu Modus bepaalt wat PicoChess met de huidige stelling doet.

### Modi kiezen op een fysiek e-bord

Op een fysiek e-bord kun je deze modi vanuit de normale beginstelling kiezen
door een extra witte dame op de vijfde rij te zetten. PicoChess bevestigt de
gekozen modus; zet het bord daarna terug in de normale beginstelling.

Zet de extra witte dame op:

- **a5** voor Spelen
- **b5** voor PGN afspelen
- **c5** voor Zetten invoeren · Tips
- **d5** voor Zetten invoeren · Score
- **e5** voor Partij voor twee
- **f5** voor Analyse
- **g5** voor Oefenen
- **h5** voor Twee spelers op afstand

Hand & Brein kies je in het menu Modus op het web; hiervoor is er geen snelkeuze
met een extra dame.

### Spelen

Spelen is de gebruikelijke modus om tegen de engine te spelen. Jij speelt met de
ene kleur en de engine met de andere. De klok en het verloop van de zetten
werken zoals in een gewone partij.

Gebruik deze modus als je een standaardpartij tegen de gekozen engine wilt
spelen.

### Oefenen

Oefenen is een speelmodus die bedoeld is voor begeleid oefenen. Het is nog
steeds een modus waarin de gebruiker tegen de engine speelt, maar PicoChess kan
trainingsgedrag toepassen, afhankelijk van de gekozen engine en de instellingen
van de tutor.

Gebruik deze modus als je wilt oefenen en niet alleen een partij wilt spelen
alsof die voor de rating telt.

### Zetten invoeren · Tips

Met Zetten invoeren · Tips voer je de zetten voor beide kanten in, terwijl
PicoChess voorgestelde zetten toont. De engine speelt niet automatisch als je
tegenstander, en de zetten worden in de notatie van de partij vastgelegd.

Gebruik deze modus als je hulp wilt bij het vinden van zetten terwijl je zelf
beide kanten blijft besturen.

### Zetten invoeren · Score

Met Zetten invoeren · Score voer je de zetten voor beide kanten in, terwijl
PicoChess de evaluatie en zoekdiepte van de engine toont. De score wordt normaal
gesproken vanuit het oogpunt van Wit getoond: een positieve score is gunstig
voor Wit en een negatieve score is gunstig voor Zwart. De zetten worden in de
notatie van de partij vastgelegd.

Gebruik deze modus als je vooral wilt weten wie er beter staat en hoeveel.

### Analyse

Analyse is vrije analyse met de gekozen hoofdengine. PicoChess analyseert de
huidige stelling zonder voor een van beide kanten zetten te doen.

Gebruik deze modus om een stelling te bestuderen, een PGN-stelling te
controleren of beide kanten te analyseren zonder een gewone partij te beginnen.

#### Tijdelijk varianten verkennen tijdens een partij

Er zijn twee manieren om een stelling te onderzoeken zonder de uitgeprobeerde
zetten in de huidige partij op te nemen.

**Verkennen** is de optie die alleen in de webclient bestaat. Zet in het
analysegebied **Verkennen** op **Aan** en doe daarna reglementaire proefzetten
op het webbord. De bordstatus begint met `Explore:` zolang deze tijdelijke
variant actief is. Het fysieke bord, de partij in de backend en de opgeslagen
PGN blijven ongewijzigd. Zet **Verkennen** weer op **Uit** om op het webbord
terug te keren naar de actuele stelling van de partij.

Gebruik **Modus > Analyse** als je wilt dat PicoChess zelf een tijdelijke
stelling analyseert, vooral als je een fysiek e-bord gebruikt. Bij het openen
van Analyse wordt een controlepunt van de huidige partij opgeslagen. Je kunt
stukken verplaatsen, zetten invoeren, de kant die aan zet is wijzigen of een
stelling opzetten voor analyse zonder die opgeslagen partij te vervangen.

Om terug te keren open je het menu Modus en gebruik je de bijbehorende opdracht
**Terug naar**. PicoChess herstelt eerst de opgeslagen partij. Met een fysiek
e-bord zet je de stukken terug in de herstelde stelling en wacht je op de
bevestiging van de stelling voordat de partij in de vorige modus verdergaat.
Zonder fysiek e-bord keer je direct terug.

Als je een andere modus kiest in plaats van de opdracht Terug naar, wordt de
huidige stelling uit Analyse de nieuwe actuele stelling.

### PGN afspelen

PGN afspelen is bedoeld om zet voor zet door een geladen PGN-partij te gaan of
die af te spelen. Dit staat los van het spelen van een nieuwe partij tegen een
engine.

Gebruik deze modus als je een bestaande partij zet voor zet wilt nabekijken.

### Hand & Brein

Hand & Brein opent een keuze tussen de coachmodi Brein en Hand.

- Brein: PicoChess geeft automatisch hulp over het soort zet of idee waarnaar je
  moet zoeken.
- Hand: PicoChess laat je een stuk optillen om te vragen of dat stuk deel
  uitmaakt van een goede zet.

Deze modi hangen samen met het coachgedrag van PicoTutor en zijn vooral nuttig
voor training.

### Partij voor twee

Met Partij voor twee kunnen twee mensen op het fysieke bord spelen, terwijl
PicoChess toekijkt zonder voor een van beide kanten te spelen. De klok kan nog
steeds worden gebruikt en de engine kan stil op de achtergrond meedenken.

Gebruik deze modus voor partijen tussen twee mensen waarbij PicoChess moet
meekijken.

### Twee spelers op afstand

Twee spelers op afstand is bedoeld voor een partij waarin de ene speler de
webclient gebruikt en de andere het fysieke bord.

Gebruik dit alleen als je van plan bent met een speler op afstand via het web te
spelen.

## 6. Menu Engine

Met het menu Engine kies je de schaakengine en, indien beschikbaar, het niveau
ervan.

### Modern

Moderne engines zijn actuele engines die bedoeld zijn voor gewoon spelen en
analyseren.

### Retro

Retro-engines emuleren oudere schaakcomputers of oudere speelstijlen. Sommige
retro-engines hebben speciale instellingen voor snelheid, geluid, weergave en
afbeeldingen in het menu Systeem.

### Speciaal

Speciaal bevat de engines die in de engineconfiguratie van PicoChess als
voorkeur zijn gemarkeerd.

### Engineniveaus

Nadat je een engine hebt gekozen, kan PicoChess een lijst met niveaus tonen. Dit
kunnen Elo-niveaus, vaardigheidsniveaus, persoonlijkheden of andere opties zijn
die specifiek zijn voor de engine.

Het wijzigen van de engine of het niveau heeft invloed op toekomstige zetten en
analyses van de engine. Zetten die al zijn gespeeld, veranderen niet.

## 7. Menu Tijd

Met het menu Tijd bepaal je hoeveel tijd de engine en de spelers gebruiken.

### Blitz: minuten per partij

Elke kant krijgt een vast aantal minuten voor de hele partij.

Gebruik dit voor gewone partijen op tijd, zoals 5 minuten of 15 minuten.

### Fischer: partij plus increment

Elke kant krijgt een beginhoeveelheid tijd plus een increment die na elke zet
wordt bijgeteld.

5+3 betekent bijvoorbeeld 5 minuten voor de partij en 3 seconden erbij na elke
zet.

### Toernooi

Toernooitempo's gebruiken een meer gestructureerde opzet met een aantal zetten,
een hoofdbedenktijd en incrementen of extra perioden.

Gebruik dit voor langere partijen die op toernooitempo's moeten lijken.

### Vaste tijd: seconden per zet

De engine krijgt voor elke zet een vast aantal seconden.

Gebruik dit als je voorspelbare reactietijden van de engine wilt in plaats van
een volledige partijklok.

### Zoekdiepte

De engine zoekt tot een vaste diepte in plies. Een ply is één halve zet.

Gebruik dit voor tests of analyses waarbij je wilt dat de engine op een bekende
zoekdiepte stopt.

### Knooppunten

De engine doorzoekt een vast aantal knooppunten. Een knooppunt is een doorzochte
stelling in de zoekboom van de engine.

Gebruik dit vooral voor tests, vergelijkingen of speciale engineopstellingen.

## 8. Menu Engineboek

Met het menu Engineboek kies je het openingsboek dat de spelende engine
gebruikt.

Met een openingsboek kan de engine bekende openingszetten direct spelen in
plaats van vanaf de eerste zet te rekenen. Als je Uit of Geen boek kiest, rekent
de engine vanaf het begin.

Deze instelling is voor het boek van de spelende engine. Ze staat los van elk
webtabblad dat alleen openingsinformatie aan de gebruiker toont.

Het tabblad **Boeken** wijzigt alleen de zetten en statistieken uit het
openingsboek die in de webclient worden getoond. Als je daar een boek kiest,
verandert het openingsboek dat de engine gebruikt **niet**. Gebruik
**Menu > Engineboek** om het boek van de engine te wijzigen.

## 9. Menu Tutor

Met het menu Tutor bedien je de functies van PicoTutor. PicoTutor kan partijen
volgen, zetten evalueren, hints geven en commentaar maken.

### Bewaker

Met Bewaker zet je het meekijken van PicoTutor aan of uit. Als dit is
ingeschakeld, volgt PicoTutor de partij en kan hij fouten of nuttige informatie
melden.

Gebruik dit als je feedback wilt tijdens het spelen of nabeschouwen.

### Coach

Met Coach bepaal je hoe actief PicoTutor helpt.

- Uit: geen hulp van de coach.
- Aan: normale feedback van de coach.
- Optillen: vraag om hulp door een stuk op te tillen.
- Brein: automatische hints in de stijl van het brein.
- Hand: vraag of een opgetild stuk een goede kandidaat is.

De instellingen van de coach kunnen het spelverloop beïnvloeden, omdat ze
veranderen wanneer en hoe hints of trainingsfeedback verschijnen.

### Verkenner

Verkenner schakelt, waar beschikbaar, informatie in om openingen of stellingen
te verkennen.

Gebruik dit om extra begeleiding te krijgen over bekende stellingen of
openingskeuzes.

### Commentaar

Met Commentaar bepaal je of PicoTutor commentaar voor de PGN opslaat.

- Uit: geen commentaar van de tutor.
- Engine: commentaar bij evaluaties die voor de engine relevant zijn.
- Alle: ook ruimer commentaar van de tutor.

Dit commentaar kan later in opgeslagen PGN-bestanden verschijnen.

### Kans

Met Kans bepaal je hoe vaak bepaald commentaar of bepaalde feedback van de tutor
wordt gegeven. Bij een hogere waarde is de kans groter dat PicoTutor commentaar
geeft.

### Hint

Hint vraagt PicoChess om een hint in de huidige stelling.

## 10. Menu Stelling

Het menu Stelling wordt gebruikt om PicoChess, het webbord en een fysiek e-bord
gelijk te houden.

### Aan zet

Stelt in of Wit of Zwart aan zet is bij het scannen van een fysieke stelling.

Dit is van belang, omdat dezelfde plaatsing van de stukken een andere
reglementaire stelling kan zijn, afhankelijk van wie er aan zet is.

### Bordzijde

Stelt in of het fysieke bord wordt gebruikt met Wit aan de normale onderkant of
met Zwart onderaan.

Gebruik dit als je het fysieke bord hebt omgedraaid.

### Chess960

Schakelt de rokaderegels van Chess960 in bij het instellen van een stelling.

Gebruik dit alleen voor stellingen van Chess960/Fischer Random en controleer of
de gekozen engine Chess960 ondersteunt.

### Rokade

Stelt de rokaderechten voor de gescande stelling in:

- Wit O-O
- Wit O-O-O
- Zwart O-O
- Zwart O-O-O

Rokaderechten zijn niet te zien aan alleen de plaatsing van de stukken, dus
PicoChess heeft deze informatie nodig bij het instellen van een eigen stelling.

### Scannen: E-bord lezen

Scannen leest de huidige stelling op het fysieke e-bord en laat PicoChess die
stelling gebruiken. Dit is handig als de stukken op het e-bord de stelling
vormen van waaruit je wilt beginnen.

Gebruikelijke werkwijze:

1. Zet de stukken op het e-bord.
2. Stel Aan zet, Bordzijde, Chess960 en de rokaderechten in.
3. Kies Scannen.
4. PicoChess begint vanuit de gescande stelling van het e-bord.

### Stelling zetten: E-bordstelling zetten

Stelling zetten stuurt de op dat moment geselecteerde web- of PGN-stelling naar
PicoChess. Als een fysiek e-bord is aangesloten, zet je de stukken op het e-bord
daarna zo neer dat ze overeenkomen met die stelling.

Gebruikelijke werkwijze:

1. Klik op een zet in de PGN-zettenlijst om de stelling na die zet te
   selecteren.
2. Open Stelling.
3. Kies Stelling zetten.
4. PicoChess vergeet de latere PGN-zetten en bewaart het verloop van de partij
   tot aan het geselecteerde punt.
5. Zet de stukken op het e-bord zo dat ze overeenkomen met de geselecteerde
   stelling.
6. Speel verder of kies een analysemodus.

Het beoogde resultaat is dat de webclient, de toestand van de partij in de
backend en het fysieke e-bord allemaal dezelfde stelling en hetzelfde verloop
van zetten hebben.

## 11. Menu Partij

Het menu Partij bevat directe acties voor de partij.

### Nieuwe partij

Begint een nieuwe partij. Hiermee wordt de toestand van de huidige partij gewist
en begin je weer met een schone partij.

### Hint

Vraagt PicoChess om een hint in de huidige stelling.

### Zet terug

Neemt de vorige zet terug. Als je dit herhaalt, kun je stap voor stap
teruggaan in de partij.

Houd op een fysiek e-bord de stukken gelijk met de teruggenomen stelling.

### Opslaan

Slaat de huidige partij op in een geheugenplaats.

### Laden

Laadt een opgeslagen partij uit een geheugenplaats, of laadt de laatste partij.

### Partij beëindigen

Stelt het resultaat van de partij handmatig in:

- Wit wint
- Zwart wint
- Remise

Gebruik dit als het resultaat bekend is, maar niet automatisch is herkend.

### Andere zet

Vraagt om een andere zet van de engine als er een zet van de engine beschikbaar
is of wacht.

Gebruik dit als je het eerste voorstel van de engine niet wilt spelen.

### Laatste voortzetten

Gaat verder vanaf de laatste partij of de laatst opgeslagen stelling, waar dit
wordt ondersteund.

### Kanten wisselen

Wisselt de kant waarmee de gebruiker speelt. De bordoriëntatie in de webclient
kan daarbij ook omdraaien.

### Opgeven

Geeft de huidige partij op. Dit is alleen beschikbaar als er een partij actief
is.

### Zet nu

Stopt het zoeken van de engine en vraagt de engine om direct te zetten. Dit is
alleen beschikbaar als de engine nadenkt.

### Speler

Stelt de naam en Elo van de speler in. Deze informatie kan in de PGN-headers
worden gebruikt.

### PGN downloaden

Downloadt de huidige partij als PGN-bestand via de browser.

### PGN uploaden

Opent de uploadpagina voor PGN, zodat een PGN in PicoChess kan worden geladen.

## 12. Menu Systeem

Het menu Systeem bevat instellingen voor apparaat, geluid, taal, stem, retro en
onderhoud.

### Uitschakelen

Bevat systeemacties:

- Afsluiten
- Herstarten
- PicoChess afsluiten
- PicoChess bijwerken

Gebruik deze voorzichtig. Afsluiten en herstarten hebben gevolgen voor de
Raspberry Pi of het hostsysteem.

### Info

Toont systeeminformatie, zoals de versie van PicoChess, de git-status,
IP-adressen, locatie en batterij-informatie, waar beschikbaar.

### Picochess.ini

Opent de instellingenpagina om de configuratie van PicoChess te bewerken.

### Geluid op dit apparaat

Alleen telefoons en computers in het netwerk hebben deze knop. Hij doet
hetzelfde als de knop "Geluid" op de partijpagina: is hij ingeschakeld, dan
spreekt dit apparaat met de stem die bij Computerstem en Spelerstem is gekozen.
Is daar geen stem gekozen, dan spreekt de browser met een eigen stem in de
ingestelde taal. De browser onthoudt de instelling; na het opnieuw openen van de
pagina spreekt hij vaak pas na de eerste tik. Zolang je de knop niet hebt
gebruikt, gaat het geluid vanzelf aan wanneer je op het scherm van dit apparaat
tegen de engine speelt.

### Alleen telefoon/pc spreekt

Uit: de schaakcomputer spreekt zelf, apparaten met ingeschakeld geluid
spreken ook. Hij zwijgt alleen zolang het geluid van het apparaat waarop je
speelt vanzelf is aangegaan en de pagina daar te zien is. Aan: zolang er minstens één apparaat met ingeschakeld geluid
verbonden is, blijft de luidspreker van de schaakcomputer stil.

### Audio-backend

Kiest de lokale audio-backend:

- Native: bedoeld voor systemen met Wayland/PipeWire.
- SoX: ouder afspeelpad voor X11 of verouderde systemen.

Dit is een technische instelling en het kan nodig zijn PicoChess te herstarten.

### Signaaltonen

PicoChess kan bij zetten, bevestigingen en een verkeerde stelling piepen of tonen spelen. Uit, Sommige piepjes en
Alle piepjes gaan over de DGT-klok. De vier klanken komen uit de luidspreker, vervangen het piepen en gelden meteen:

- Uit
- Sommige piepjes
- Alle piepjes
- Houten blokken
- Marimba
- Klokken
- Eenvoudige tonen

### Taal

Stelt de taal van PicoChess in. De huidige keuzes in het menu zijn onder andere
Engels, Duits, Nederlands, Frans, Spaans en Italiaans.

### Computerstem

Kiest de spreker voor de stem van de computer/engine voor gesproken
aankondigingen van zetten en de uitvoer van PicoTalker. Met Dempen schakel je
die stem uit.
De sprekers `clara` en `kristin` (Engels) en `thorsten` (Duits) horen bij PicoChess en
hebben alle aankondigingen. Is de gekozen spreker er niet meer, dan valt een
van hen of een andere spreker van de taal in. Een ster markeert sprekers die
je zelf hebt toegevoegd; je bent zelf verantwoordelijk voor het recht om ze te
gebruiken. Zie `docs/voices.md`.

### Spelerstem

Kiest de spreker voor de stem van de speler. Met Dempen schakel je die stem uit.

### Gesproken zetten

De voorkeuren voor gesproken zetten. Elke keuze geldt meteen en blijft bewaard.

- **Uitgesproken zetten**: geen zetten, alleen die van de tegenstander
  (standaard) of beide kanten. Schaak, mat, pat, remise en een remiseaanbod, het
  einde van de partij, verstreken tijd en ongeldige zetten worden altijd
  uitgesproken. Bij "geen zetten" maakt PicoChess ook geen opmerkingen.
  Aanwijzingen vallen hier niet onder. Worden beide kanten op één bord gespeeld,
  dan is geen zet van een tegenstander: alle zetten hoor je dan alleen met "beide
  kanten". Bij het naspelen wordt elke zet genoemd, behalve bij "geen zetten".
  Twee spelers aan de schaakklok op het scherm worden niet gestoord.
- **“Pion” meezeggen**: standaard "pion, E vier", anders alleen "E vier".
- **Slaan uitspreken**: volledig ("dame slaat de toren op F drie") of kort
  ("dame slaat toren, F drie"). Kunnen twee pionnen slaan, dan wordt ook de lijn
  genoemd.
- **Beginveld meezeggen**: standaard uit. Als het aan staat, noemt elke
  aankondiging het veld waar het stuk vandaan komt ("paard van G een naar F
  drie"). Kunnen twee gelijke stukken naar een veld, dan wordt het altijd
  genoemd.
- **Naam van de rokades**: kort en lang, of klein en groot.
- **Uitspraak van de rokade**: hoe het Duitse woord klinkt.

De laatste vijf tegels verschijnen alleen als de gekozen spreker de opnamen
heeft: alle bij "thorsten" (Duits), alle behalve de laatste bij "clara" en
"kristin" (Engels). Na een tik hoor je een
voorbeeld. Is er geen spreker gekozen en spreekt de browser, dan verschijnen ze
allemaal behalve de laatste.

Is de spelerstem gedempt, dan wordt na eigen zetten niets gezegd. Spreekt niemand
een noodzakelijke melding uit, bijvoorbeeld omdat de stem gedempt is of het volume
op nul staat, dan verschijnt ze even in grote letters op de pagina. Een telefoon of
pc toont ze als het geluid daar uit staat.

### Stemsnelheid

Wijzigt de afspeelsnelheid van de stem. Lagere waarden zijn langzamer en hogere
waarden zijn sneller.

### Volume

Wijzigt het volume van de stem.

### Retrosnelheid

Regelt de afspeelsnelheid van retro-engines. Dit heeft invloed op engines in
retro- of MAME-stijl en kan variëren van lage percentages tot de maximale
snelheid.

### Retrogeluid

Zet het geluid van retro-engines aan of uit, waar dit wordt ondersteund.

### Retroweergave

Zet de ondersteuning voor het display of de afbeeldingen van retro-engines aan
of uit, waar dit wordt ondersteund.

### Retrovenster

Kiest of de retro-afbeeldingen in een venster of op volledig scherm starten,
waar dit wordt ondersteund.

### Retroweergave

Toont de volgende artwork-weergave van de retro-engine. Tik nog eens voor de volgende.
Til op een elektronisch bord beide koningen op en zet ze terug voor hetzelfde effect. De
weergave blijft bewaard voor de volgende start van die engine.

### Retro-info

Toont de huidige functievlaggen van de retro-engine.

### Voorkeuren

Bevat voorkeuren voor weergave en notatie:

- Klokzijde: kies of de klok links of rechts wordt getoond.
- Notatie: kies korte of lange zettennotatie.
- Bevestigen: zet bevestigingsmeldingen aan of uit.
- Hoofdletters: toon de tekst van de klok in hoofdletters of normaal.
- Enginenaam: toon of verberg de naam van de engine.

### E-bord

Kiest het type fysiek bord:

- DGT
- Certabo
- ChessLink
- ChessNut
- iChessOne
- Geen

Kies Geen voor gebruik via alleen het web.

### WiFi/BT

Bevat hulpacties voor netwerk en Bluetooth:

- Hotspot omschakelen
- Bluetooth omschakelen
- Bluetooth herstellen

Gebruik deze bij het instellen of herstellen van de verbinding.

## 13. Menu Weergave

Met het menu Weergave verander je het uiterlijk van de webclient.

### Bord

Kiest de kleur of het thema van het bord. Voorbeelden zijn Blauw, Groen, Metaal,
Natuurlijk hout, Krant, Zacht en Hout.

### Stukken

Kiest de stukkenset: Cburnett, Chessnut, Fantasy of Merida (de standaard).

### Thema

Kiest het thema van de webinterface:

- Donker
- Licht
- Tijd
- Automatisch

### Klok met wijzers

Met het uiterlijk "Ivoor en zwart" kunnen de klokken van de partijpagina
wijzers en een vlaggetje hebben, met kleine cijfers eronder of zonder. Dat
vraagt één vaste tijd voor de hele partij, bijvoorbeeld 15 minuten; bij elk
ander tempo blijven de cijfers. Om 6 uur is de tijd om: het vlaggetje valt, de
ring wordt rood en de schaakcomputer laat een gong horen. "Geluiden van de klok met wijzers" kiest
gong, tikken, allebei of geen van beide.

### Scherm blijft aan tijdens de partij

Alleen op telefoons en computers in het netwerk. Zolang er een partij loopt en
deze pagina zichtbaar is, gaat het scherm niet uit en start er geen
schermbeveiliging. Na een uur zonder zet en zonder aanraking stopt dit. De
browser onthoudt de keuze voor dit apparaat. In Safari en op een iPhone of iPad
kan het niet zonder HTTPS; de tegel zegt dat dan.

## 14. Veelgebruikte werkwijzen

### Verdergaan vanuit een PGN-stelling op een fysiek e-bord

1. Laad of speel een partij, zodat de PGN-zettenlijst zichtbaar is.
2. Klik op de PGN-zet waarvan je de resulterende stelling wilt.
3. Open Stelling > Stelling zetten.
4. Zet de fysieke stukken zo dat ze overeenkomen met de geselecteerde stelling.
5. Wacht tot PicoChess de stelling bevestigt.
6. Kies Spelen, Analyse of een andere modus.

### Beginnen vanuit een stelling die al op het e-bord staat

1. Zet de stelling op het fysieke bord.
2. Open Stelling.
3. Stel Aan zet, Bordzijde, Chess960 en de rokaderechten in.
4. Kies Scannen.
5. Speel of analyseer verder vanuit de gescande stelling.

### Een afgelopen partij analyseren

1. Open of beëindig een partij.
2. Klik op zetten in de PGN-lijst om stellingen te bekijken.
3. Kies Modus > Analyse voor engine-analyse vanuit de geselecteerde stelling.
4. Gebruik het analysegebied en de PGN-lijst om door de partij te gaan.

### Een partij opslaan of exporteren

1. Gebruik Partij > Opslaan om op te slaan in een geheugenplaats van PicoChess.
2. Gebruik Partij > PGN downloaden om de PGN via de browser te downloaden.
3. Gebruik eerst Partij > Partij beëindigen als je het resultaat handmatig moet
   instellen.

## 15. Problemen oplossen

### Het webbord en het fysieke bord komen niet overeen

Gebruik Stelling > Scannen als het fysieke bord klopt.

Gebruik Stelling > Stelling zetten als de web- of PGN-stelling klopt en je het
fysieke bord daarmee in overeenstemming wilt brengen.

### De engine doet geen zet

Controleer of je in een speelmodus zit, zoals Spelen of Oefenen. In Analyse,
Zetten invoeren · Tips, Zetten invoeren · Score, Partij voor twee en PGN
afspelen kan de engine analyseren of toekijken zonder als je tegenstander te
spelen.

### De PGN-zettenlijst lijkt niet te kloppen

Doe pas een zet nadat PicoChess de stelling heeft gesynchroniseerd. Als je
Stelling zetten gebruikt, wacht dan op de bevestiging dat de stelling is
ingesteld voordat je verdergaat.

### Er is geen geluid

Controleer Systeem > Volume, Computerstem, Spelerstem, Geluid op dit apparaat en
Audio-backend. Als je Native-audio gebruikt op Wayland/PipeWire, kan het zijn
dat het systeem de vereiste ALSA-ondersteuning van PipeWire en een herstart van
PicoChess nodig heeft.

### Een telefoon op afstand lijkt geluid af te spelen op de Raspberry Pi

Als de telefoon via Bluetooth met de Raspberry Pi is verbonden, kan het geluid
van de telefoon worden teruggeleid naar de luidsprekers van de Pi. Verbreek de
Bluetooth-audioverbinding voordat je webaudio op afstand test.

## 16. Woordenlijst

### Backend

Het PicoChess-programma dat op de Raspberry Pi of de hostcomputer draait.

### E-bord

Een elektronisch schaakbord, zoals DGT, Certabo, ChessLink, ChessNut of
iChessOne.

### Engine

Het schaakprogramma dat zetten of analyses berekent.

### FEN

Een tekstbeschrijving van een schaakstelling, met de stukken, de kant die aan
zet is, de rokaderechten, het en-passantveld en de zettentellers.

### PGN

Een tekstformaat om een schaakpartij en de bijbehorende zettenlijst vast te
leggen.

### Ply

Eén halve zet. De zet van Wit is één ply; het antwoord van Zwart is een volgende
ply.

### PicoTutor

Het tutoronderdeel van PicoChess dat partijen kan volgen, coachen, evalueren en
van commentaar voorzien.
