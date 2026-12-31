# Guía rápida de PicoChess

Escrita para esta versión de PicoChess por Andreas Rieger y Claude (IA de Anthropic), 2026. Licencia: CC BY-SA 4.0.

La mayoría de los ajustes se hacen solo con las piezas: coloca la posición inicial y pon una **segunda dama** en una de las casillas de abajo; después quítala. La página web y el menú del reloj hacen lo mismo.

## Partida nueva

Coloca todas las piezas en la posición inicial, elige tus ajustes y haz tu jugada. Para jugar con negras, pulsa la palanca del reloj antes de la primera jugada, o elige el color en Partida nueva de la página web.

## Fuerza de juego (dama negra)

a5 es el nivel más fácil y h5 el más fuerte. No todos los motores tienen niveles; algunos tienen valores Elo o personalidades.

## Motor (dama negra)

a6 a h6 eligen uno de los ocho primeros motores de tu lista.

## Libro de aperturas (dama negra)

a3 a h3 eligen los libros 1 a 8 de tu lista, a4 a h4 los libros 9 a 16.

## Control de tiempo (dama blanca)

- **Tiempo fijo por jugada, a6 a h6**: a6 = 1 s, b6 = 3 s, c6 = 5 s, d6 = 10 s, e6 = 15 s, f6 = 30 s, g6 = 60 s, h6 = 90 s
- **Tiempo para toda la partida, a4 a h4**: a4 = 1 min, b4 = 3 min, c4 = 5 min, d4 = 10 min, e4 = 15 min, f4 = 30 min, g4 = 60 min, h4 = 90 min
- **Fischer: tiempo de la partida más incremento en segundos, a3 a h3**: a3 = 1 min + 1 s, b3 = 3 min + 2 s, c3 = 5 min + 3 s, d3 = 10 min + 5 s, e3 = 15 min + 10 s, f3 = 30 min + 15 s, g3 = 60 min + 20 s, h3 = 90 min + 30 s

## Modo (dama blanca)

- a5 **Normal**: juegas contra el ordenador (modo habitual)
- b5 **Repetir partida PGN**: reproduce una partida guardada
- c5 **Sugerir jugadas**: sugiere jugadas mientras mueves los dos bandos
- d5 **Mostrar evaluación**: muestra la evaluación de la posición
- e5 **Observar partida**: observa y muestra el tiempo restante
- f5 **Analisis**: analiza la posición, con jugadas y evaluación
- g5 **Modo entrenamiento**: jugar con consejos y comentarios
- h5 **Remoto**: jugar contra alguien por la red

## Abandonar o tablas (reyes en el centro)

Las demás piezas pueden quedarse; despeja solo las dos casillas de destino. Si hay otras piezas en las filas 4 y 5, deja los reyes un momento y las demás piezas como en la partida. Si un rey ya estaba en el centro y al otro le basta un paso para ponerse a su lado, esas dos filas deben estar vacías por lo demás.

- Ganan las blancas: reyes en d5 y e4
- Ganan las negras: reyes en d4 y e5
- Tablas: los reyes uno al lado del otro en d4 y e4, o en d5 y e5

**Abandonar solo con tu propio rey** (contra el ordenador): ponlo en una casilla a la que no pueda mover. Al cabo de unos cuatro segundos, la pantalla y el reloj indican otra casilla. Pon el rey allí y déjalo tres segundos: habrás abandonado. Si lo devuelves a su sitio, la partida sigue.

Nada de esto funciona con el menú del reloj abierto. En Lichess nadie abandona así; solo la señal de tablas, con las filas 4 y 5 vacías por lo demás, funciona allí: ofrece tablas o acepta la oferta del rival.

## Apagar y reiniciar

- **Apagar:** sustituye el rey blanco de e1 por una segunda dama blanca.
- **Reiniciar:** sustituye el rey negro de e8 por una segunda dama negra.

No desenchufes hasta que el ordenador se haya detenido.

Mientras Lichess esté activado, la dama no cambia ni el motor, ni el nivel, ni el modo. Mientras una app de ajedrez, el entrenador o dos jugadores con el reloj usen el tablero, una dama no hace nada, ni siquiera apagar; para eso usa la página web.
