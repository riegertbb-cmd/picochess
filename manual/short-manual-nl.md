# PicoChess korte handleiding

Voor deze versie van PicoChess geschreven door Andreas Rieger en Claude (AI van Anthropic), 2026. Licentie: CC BY-SA 4.0.

De meeste instellingen gaan alleen met de stukken: zet de beginstelling op en zet een **tweede dame** op een van de velden hieronder. Haal haar daarna weer weg. De webpagina en het menu van de klok kunnen hetzelfde.

## Nieuwe partij

Zet alle stukken in de beginstelling, kies je instellingen en doe je zet. Wil je met zwart spelen, druk dan vóór de eerste zet op de hendel van de klok, of kies de kleur bij Nieuwe partij op de webpagina.

## Speelsterkte (zwarte dame)

a5 is het makkelijkste niveau, h5 het sterkste. Niet elke engine heeft niveaus; sommige hebben Elo-waarden of persoonlijkheden.

## Engine (zwarte dame)

a6 tot h6 kiezen een van de eerste acht engines uit je lijst.

## Openingsboek (zwarte dame)

a3 tot h3 kiezen de boeken 1 tot 8 uit je boekenlijst, a4 tot h4 de boeken 9 tot 16.

## Bedenktijd (witte dame)

- **Vaste tijd per zet, a6 tot h6**: a6 = 1 s, b6 = 3 s, c6 = 5 s, d6 = 10 s, e6 = 15 s, f6 = 30 s, g6 = 60 s, h6 = 90 s
- **Tijd voor de hele partij, a4 tot h4**: a4 = 1 min, b4 = 3 min, c4 = 5 min, d4 = 10 min, e4 = 15 min, f4 = 30 min, g4 = 60 min, h4 = 90 min
- **Fischer: tijd voor de partij plus increment in seconden, a3 tot h3**: a3 = 1 min + 1 s, b3 = 3 min + 2 s, c3 = 5 min + 3 s, d3 = 10 min + 5 s, e3 = 15 min + 10 s, f3 = 30 min + 15 s, g3 = 60 min + 20 s, h3 = 90 min + 30 s

## Modus (witte dame)

- a5 **Normaal**: je speelt tegen de computer (gewone modus)
- b5 **PGN Replay**: speelt een opgeslagen partij na
- c5 **Hint**: stelt zetten voor terwijl jij voor beide kanten zet
- d5 **Eval.Score**: toont de waardering van de stelling
- e5 **Observeren**: kijkt mee en toont de resterende tijd
- f5 **Analyseren**: analyseert de stelling met zetten en waardering
- g5 **Training**: spelen met tips en feedback
- h5 **Remote**: tegen iemand over het netwerk spelen

## Opgeven of remise (koningen in het midden)

Andere stukken mogen blijven staan; maak alleen de twee doelvelden vrij. Staan er nog andere stukken op de 4e en 5e rij, laat de koningen dan even staan en de overige stukken zoals in de partij. Stond een koning al in het midden en hoeft de andere maar één stap te doen om ernaast te staan, dan moeten die twee rijen verder leeg zijn.

- Wit wint: koningen op d5 en e4
- Zwart wint: koningen op d4 en e5
- Remise: de koningen naast elkaar op d4 en e4, of op d5 en e5

**Opgeven met alleen je eigen koning** (tegen de computer): zet hem op een veld waar hij niet heen mag. Na ongeveer vier seconden noemen het scherm en de klok een ander veld. Zet de koning daar neer en laat hem drie seconden staan, dan heb je opgegeven. Zet je hem terug, dan gaat de partij verder.

Geen van beide werkt terwijl het klokmenu open is. Op Lichess geeft niemand zo op; alleen het remiseteken met verder lege 4e en 5e rij werkt daar: het biedt remise aan of neemt een aanbod van de tegenstander aan.

## Uitschakelen en opnieuw starten

- **Uitschakelen:** vervang de witte koning op e1 door een tweede witte dame.
- **Opnieuw starten:** vervang de zwarte koning op e8 door een tweede zwarte dame.

Trek de stekker pas uit als de computer gestopt is.

Zolang Lichess aanstaat, verandert de dame niets aan engine, niveau of modus. Zolang een schaakapp, de schaaktrainer of twee spelers aan de schaakklok het bord gebruiken, doet een dame niets, ook niet uitschakelen; gebruik daarvoor de webpagina.
